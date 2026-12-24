#!/usr/bin/env python3
# 雷达和摘要抓取器的单元测试。全用本机起的假网站，不连外网，不碰真台账。
# 跑法：python3 雷达/单元测试.py                     全部，半分钟左右
#       python3 雷达/单元测试.py --对照 另一份雷达.py   再核对两份雷达的清单和标题闸是不是一字不差
import ast, html, http.server, importlib.util, json, os, pathlib, runpy, shutil, subprocess, sys, tempfile, threading, time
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


def use_fake(port, patience=None):
    """换掉 urlopen：雷达照旧去要真网址，请求全落到本机假网站。只在测试里这样，正式清单一个字不改。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def urlopen(req, timeout=25):
        to = urllib.request.Request(f"http://127.0.0.1:{port}/" + urllib.parse.quote(req.full_url, safe=""), headers=dict(req.header_items()))
        return opener.open(to, timeout=min(timeout, patience or timeout))
    urllib.request.urlopen = urlopen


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
        "OpenAI 在慕尼黑开设德国办公室", "DeepSeek 发布新一代推理模型", "ChatGPT 开始在德国显示广告", "Nvidia 对华出口再生变数", "Anthropic 与德国电信合作",
        "La inteligencia artificial llega a los bancos",
    ], [
        "Bundestag beschließt Rentenpaket", "DAX schließt kurz vor Weihnachten im Plus", "Agentur für Arbeit meldet weniger Arbeitslose",
        "Bahn streicht Verbindungen zwischen Köln und Frankfurt", "Klinikum Kaiserslautern bekommt neuen Chef",
        "Central bank leaves interest rates unchanged", "Airline cancels hundreds of flights after storm", "British retailer plans 40 new stores",
        "Streaming service raises prices again", "Carmaker recalls 100,000 vehicles over brake fault",
        "德国联邦议院通过养老金改革", "欧洲央行维持利率不变", "大众汽车宣布裁员计划", "柏林地铁周末停运", "圣诞市场今年涨价",
        "Der lange Weg zu einem neuen Tarifvertrag im öffentlichen Dienst: Was die Einigung bedeutet und was KI damit zu tun hat",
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
    RETAIL: ([
        "Lidl setzt KI-Agenten im Kundenservice ein - Handelsblatt", "KI im E-Commerce: Otto öffnet sein Sortiment für ChatGPT - e-commerce magazin",
        "Schwarz Gruppe baut Rechenzentrum für KI in Lübbenau - heise online", "Zalando rolls out AI stylist across Europe - Reuters",
        "Kaufland tests AI cameras at self-checkout - Retail Gazette", "Zalando 用 AI 生成商品图 - 36氪",
    ], [
        "Nvidia will Europa zum KI-Schwergewicht machen - techbook", "Hochtief plant Bewerbung für KI-Gigafactory-Förderung - IT Journal",
        "Zalando Aktie: KI-Fantasie treibt den Kurs - Börse Express", "Otto Group meldet Umsatzplus im Weihnachtsgeschäft - Spiegel",
        "UK supermarkets turn to AI pricing - BBC", "亚马逊用 AI 重做推荐 - 新浪",
    ]),
    INDUSTRY: ([
        "Bosch und Microsoft: KI-Agent spart Schichtführern acht Stunden pro Woche - AD HOC NEWS", "BMW lässt humanoide Roboter in Leipzig arbeiten - MDR",
        "Siemens baut Künstliche Intelligenz für Fabriken aus - VDI nachrichten", "Airbus uses AI to cut inspection time - Flight Global",
        "Mercedes-Benz brings ChatGPT into more cars - The Verge", "BASF 用 AI 找新材料 - 财联社",
    ], [
        "Siemens Energy Aktie: Zweifel an KI-Preismacht belasten Kurs - Börse Global", "BMW ruft 100.000 Autos zurück - ADAC",
        "Mittelstand hinkt bei KI hinterher - WirtschaftsWoche", "Ford tests AI on the assembly line - Reuters",
        "Carmakers race to add AI assistants - CNBC", "特斯拉用 AI 质检 - 新浪",
    ]),
    FINANCE: ([
        "SAP stellt KI-Agenten für die Buchhaltung vor - Computerwoche", "Deutsche Telekom und Nvidia eröffnen KI-Fabrik in München - heise online",
        "Deutsche-Bank-Chef warnt vor KI-Blase - Bloomberg.com", "Allianz replaces call centre staff with AI agents - Financial Times",
        "Spotify tests AI DJ in Germany - The Verge", "ASML 预计 AI 需求继续拉动订单 - 财联社",
    ], [
        "SAP Aktie: KI-Rollenspiele für Zertifizierungen angekündigt - Börse Express", "Allianz erhöht die Dividende - Handelsblatt",
        "Commerzbank baut mit KI Stellen ab - FAZ", "Revolut launches AI assistant - TechCrunch", "Banks spend billions on AI - The Economist",
        "招商银行上线 AI 客服 - 新浪",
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
    ], [
        "Zoom öffnet seine Plattform für KI-Agenten - Telecom Handel", "Zoom öffnet seine Plattform für KI-Agenten - OnlineMarketing.de",
        "Warum Unternehmen ihre Wettbewerber mit KI beobachten - iBusiness.de", "Oracle Aktie: KI-Agenten für den Vertrieb - Börse Express",
        "KI-Agenten im Marketing: Webinar für Einsteiger - t3n", "AI agents pass the bar exam - The Guardian", "AI 智能体通过司法考试 - 新华网",
    ]),
    MARKETING: ([
        "Otto öffnet seinen Onlineshop für ChatGPT und testet KI-Werbung - iBusiness.de", "Zalando testet KI-Agenten im Kundenservice - Handelsblatt",
        "KI-Kampagne der Bahn sorgt für Spott - Horizont", "Einzelhandel setzt bei Preisen auf KI - Lebensmittel Zeitung",
        "How AI is changing retail media - Digiday", "Meta 用 AI 自动生成 Ads 素材 - 36氪",
    ], [
        "KI prüft jetzt jede Bewerbung in Sekunden - Spiegel", "KI-Marketing-Werkstatt im Landratsamt: Unternehmen lernen ChatGPT - Schwäbische",
        "KI im Marketing: Der Online-Kurs für Einsteiger – dasauge", "Nutzer befreit Smart-TV mit KI von Werbung im Menü - Golem",
        "Online-Handel wächst im Dezember kräftig - tagesschau.de", "AI model predicts storms days ahead - BBC", "AI 模型预测台风路径 - 新华网",
    ]),
    GEO: ([
        "Warum Unternehmen ihre Wettbewerber jetzt auch in KI-Antworten beobachten müssen - iBusiness.de",
        "Google AI Mode: Was Händler jetzt für ihre Sichtbarkeit tun müssen - OnlineMarketing.de", "SEO im Wandel: Wie ChatGPT Quellen auswählt - t3n",
        "AI Overviews cut clicks by a third - Search Engine Land", "Generative Engine Optimization: what ChatGPT cites - Semrush",
        "GEO 和 SEO 的区别：AI 搜索怎么挑来源 - 36氪",
    ], [
        "SEO-Webinar: So wird Ihre Marke in ChatGPT sichtbar - t3n", "KI-Gigafactory: Brüssel nennt fünf Standorte - Euractiv",
        "GEO zeigt die schönsten Fotos des Jahres - Stern", "Semrush Aktie: KI-Suche drückt auf den Kurs - Börse Express",
        "OpenAI hires a new finance chief - Reuters", "OpenAI 任命新财务主管 - 路透中文网",
    ]),
}


def test_lists(R):
    section("来源清单")
    names = [n for n, _, _ in R.RSS_FEEDS]
    check(f"{len(names)} 路订阅源，名字不重，网址都是 https", len(names) == len(set(names)) and all(u.startswith("https://") for _, u, _ in R.RSS_FEEDS))
    for label, some in (("停用名单", R.DISABLED_SOURCES), ("综合大报名单", R.GENERAL_NEWS_SOURCES), ("宽域源名单", R.WIDE_SOURCES), ("桥闸", R.GNEWS_TITLE_GATES), ("桥噪声", R.GNEWS_NOISE)):
        check(f"{label}里的名字都在清单里", not set(some) - set(names), set(some) - set(names))
    check("每座德国、欧洲检索桥都配了标题闸", {n for n in R.GENERAL_NEWS_SOURCES if "gnews" in n} == set(R.GNEWS_TITLE_GATES))
    check("X 轮播名单不重，核心账号不在里面", len(R.X_ROTATION) == len(set(R.X_ROTATION)) and not set(R.X_ROTATION) & set(R.X_CORE))
    tree = ast.parse((HERE / "抢跑雷达.py").read_text(encoding="utf-8"))
    plain = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ("RSS_FEEDS", "HTML_CHANNELS", "X_CORE", "X_ROTATION"):
            plain[node.targets[0].id] = ast.literal_eval(node.value)
    check("清单是纯字面量（信源对账按这个读）", plain == {k: getattr(R, k) for k in ("RSS_FEEDS", "HTML_CHANNELS", "X_CORE", "X_ROTATION")})


def test_gates(R):
    section("标题闸")
    for name, (keep, drop) in GATES.items():
        check(f"{name}：该收的 {len(keep)} 条都收", all(R.rss_title_ok(name, t) for t in keep), [t for t in keep if not R.rss_title_ok(name, t)])
        check(f"{name}：该丢的 {len(drop)} 条都丢", not any(R.rss_title_ok(name, t) for t in drop), [t for t in drop if R.rss_title_ok(name, t)])
    check("别的来源不设闸", R.rss_title_ok("OpenAI", "Neujahrsgruß") and R.rss_title_ok("MIT News AI", "Lab notes"))
    check("先还原 HTML 实体再判", R.rss_title_ok("SZ-Digital", "K&#73;-Gesetz: Was sich ändert") and not R.rss_title_ok("SZ-Digital", None))


def test_parse(R):
    section("认订阅源")
    u = "https://example.org/a"
    got = R.parse_feed("OpenAI", rss([("Hello & <b>welcome</b>", u, 3)]))
    check("RSS：标题、网址、时间", got == [("Hello &amp; &lt;b&gt;welcome&lt;/b&gt;", u, NOW - timedelta(hours=3))], got)
    got = R.parse_feed("SakanaAI", atom([("Größe zählt", u, 5, "x")], ' xmlns="http://www.w3.org/2005/Atom" xml:lang="de"'))
    check("Atom：<entry> 带属性也认", got == [("Größe zählt", u, NOW - timedelta(hours=5))], got)
    got = R.parse_feed("x", rss([("T", u, 2)], date="dc:date").replace("<item>", '<item rdf:about="1">'))
    check("RSS：没有 pubDate 就看 dc:date，<item> 带属性也认", got == [("T", u, NOW - timedelta(hours=2))], got)
    check("没写时间的，时间是空的", R.parse_feed("x", rss([("T", u, None)]))[0][2] is None)
    whole = rss([("Erstens", u, 1), ("Zweitens", u + "2", 1)])
    check("断在半路的 XML：完整的那条照收", [t for t, _, _ in R.parse_feed("x", whole[:whole.index("Zweitens") + 4])] == ["Erstens"])
    check("空白、网页、乱码：一条都没有，也不报错", [R.parse_feed("x", t) for t in ("", "<html><body><h1>Zugriff verweigert</h1></body></html>", "\x00<item><entry>")] == [[], [], []])
    raw = rss([("Prüfung für Künstliche Intelligenz – „groß“", u)], '<?xml version="1.0" encoding="ISO-8859-1"?>').encode("cp1252")
    check("ISO-8859-1：ä ö ü ß 和德文引号都在", R.parse_feed("x", R.decode_feed(raw))[0][0] == "Prüfung für Künstliche Intelligenz – „groß“")
    s = format_datetime(NOW).replace("+0000", "GMT")
    check("InfoQ 把北京时间标成 GMT：减 8 小时", R.feed_date("InfoQ中国", s) == NOW - timedelta(hours=8) and R.feed_date("OpenAI", s) == NOW)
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


def test_rss(R, site):
    section("订阅源进来以后")
    site.reset()
    R.SITE_GAP, R.RETRY_GAP = 0.01, 0.01
    by = {n: u for n, u, _ in R.RSS_FEEDS}
    site.pages = {
        by["OpenAI"]: rss([(f"Update {i}", f"https://openai.com/{i}") for i in range(20)]),
        by["Golem"]: rss([("Prüfung für KI", "https://golem.de/1")], '<?xml version="1.0" encoding="ISO-8859-1"?>').encode("cp1252"),
        by["tagesschau"]: rss([(f"Wetter am {i}. Tag", f"https://tagesschau.de/w{i}") for i in range(39)]
                              + [("KI-Verordnung: Was ab Januar gilt", "https://tagesschau.de/ki", 5, "Der Text gehört der Redaktion.", "Und das hier erst recht.")]
                              + [("Noch eine Meldung zu ChatGPT", "https://tagesschau.de/alt", 90)]
                              + [("KI ganz unten im Feed", f"https://tagesschau.de/u{i}") for i in range(20)]),
        by[RETAIL]: rss([(t, f"https://news.google.com/rss/articles/{i}") for i, t in enumerate(GATES[RETAIL][0] + GATES[RETAIL][1])]),
        by["Tech.eu"]: (403, {}, ""), by["Sifted"]: "", by["MarkTechPost"]: "<html>Bitte warten</html>",
        by["METR"]: rss([("Relative link", "/blog/x"), ("Fine", "https://metr.org/blog/y")]),
        by["Bosch新闻室"]: rss([("Sollte niemand holen", "https://bosch-presse.de/1")]),
    }
    log = []
    R.print = lambda *a, **k: log.append(" ".join(map(str, a)))
    got = R.from_rss()
    del R.print
    of = lambda n: [s for s in got if s["title"].startswith(f"[{n}] ")]
    check("一般来源看前 15 条", len(of("OpenAI")) == 15)
    check("综合大报看前 50 条，只留有 AI 字眼的", [s["title"] for s in of("tagesschau")[:2]] == ["[tagesschau] KI-Verordnung: Was ab Januar gilt", "[tagesschau] Noch eine Meldung zu ChatGPT"] and len(of("tagesschau")) == 11, len(of("tagesschau")))
    check("检索桥只留点到公司的", len(of(RETAIL)) == len(GATES[RETAIL][0]), len(of(RETAIL)))
    check("德文字母没丢", of("Golem")[0]["title"] == "[Golem] Prüfung für KI")
    check("综合大报和检索桥不写「官方」，一般来源照写", {s["note"] for s in of("tagesschau") + of(RETAIL)} == {""} and of("OpenAI")[0]["note"] == "OpenAI官方")
    check("网址不是 http 开头的不要", [s["url"] for s in of("METR")] == ["https://metr.org/blog/y"])
    check("停用的一个都不去抓", not any(u == by[n] for n in R.DISABLED_SOURCES for _, u, _ in site.hits))
    check("在用的每路都去过", {by[n] for n in by if n not in R.DISABLED_SOURCES} <= {u for _, u, _ in site.hits})
    check("抓不到的、打开了没有条目的，日志里都有名字", all(any(n in x and why in x for x in log) for n, why in (("Tech.eu", "403"), ("Sifted", "没有条目"), ("MarkTechPost", "没有条目"))), log[:3])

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
def fake_world(R):
    """给清单里每一路都配上应答：好的、坏的、卡住的都有。清单以外的网址一律 404。"""
    by = {n: u for n, u, _ in R.RSS_FEEDS}
    pages = {}
    for n, u in by.items():
        if n in R.GNEWS_TITLE_GATES:
            rows = [(t, f"https://news.google.com/rss/articles/{R.ledger_key(n + t)}?oc=5", 6,
                     '<a href="https://news.google.com/x">' + t + '</a>&nbsp;&nbsp;<font color="#6f6f6f">Verlag</font>') for t in GATES[n][0] + GATES[n][1]]
        elif n in R.GENERAL_NEWS_SOURCES:
            rows = [(t, f"https://{R.site_of(u)}/{R.ledger_key(n + t)}.html", 4 + 30 * i, "Der Vorspann der Redaktion zu dieser Meldung. " * 9, "Der ganze Artikel. " * 200)
                    for i, t in enumerate(GATES["tagesschau"][0][:5] + GATES["tagesschau"][1][:5])]
        elif n in R.WIDE_SOURCES:
            rows = [(t, f"https://{R.site_of(u)}/{R.ledger_key(n + t)}", 3) for t in GATES["IT之家"][0][:5] + GATES["IT之家"][1][:5]]
        else:
            rows = [(f"{n} model update {i}", f"https://{R.site_of(u)}/{R.ledger_key(n)}/{i}", 2 + 40 * i, "A short teaser written by the authors of this blog. " * 40) for i in range(4)]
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
            return json.dumps({"hits": [{"title": "Show HN: an LLM agent", "url": "https://example.org/hn", "points": 90, "num_comments": 5}]})
    return pages, other


def test_after(R):
    section("后面几步认得这些来源")
    B = load(REPO / "generator" / "build.py", "build")
    tiers = json.loads((REPO / "引擎" / "scoring.zh.json").read_text(encoding="utf-8"))["source_tiers"]
    item = lambda n, title: {"source_name": n, "title_src": f"[{n}] {title}", "url": "https://www.example.org/1", "source_tier": tiers.get(n, "T2")}
    check("综合大报、检索桥都登记了权威分", not [n for n in R.GENERAL_NEWS_SOURCES if n not in tiers], [n for n in R.GENERAL_NEWS_SOURCES if n not in tiers])
    check("它们在页面上都是媒体，不标官方", {B.kind_of(item(n, "KI"))["k"] for n in R.GENERAL_NEWS_SOURCES} == {"medien"})
    shops = {n: B.rubriken_of(item(n, "The big story")) for n in ("HubSpot-Marketing", "AdExchanger", AGENTS, MARKETING, GEO)}
    check("营销来源进营销栏，标题里没有营销词也进", all("marketing" in got for got in shops.values()), shops)
    check("综合大报不会因为名字进营销栏", not any("marketing" in B.rubriken_of(item(n, "KI-Gesetz tritt in Kraft")) for n in R.GENERAL_NEWS_SOURCES if n not in (AGENTS, MARKETING, GEO)))


def test_cloud(R, site):
    section("照云端的跑法，从头跑到尾")
    site.reset()
    site.pages, site.default = fake_world(R)
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        for f in ("雷达/抢跑雷达.py", "引擎/摘要抓取器.py", "引擎/共用.py"):
            (root / f).parent.mkdir(exist_ok=True)
            shutil.copy(REPO / f, root / f)
        (root / "雷达" / "面板生成器.py").write_text("open(__file__ + '.跑过', 'w')", encoding="utf-8")       # 云端不许跑它
        used = [f"https://alt.example/{i}" for i in range(300)]                       # 页面上还在用的
        old = {R.ledger_key(u): {"url": u, "title": "[OpenAI] alt", "src": "官方RSS", "sector": "AI", "pub": None, "note": "", "fresh": False, "when": "2026-01-01T00:00:00"}
               for u in used + [f"https://weg.example/{i}" for i in range(R.LEDGER_MAX)]}
        for f, d in (("data/精选库.json", {"items": [{"url": u, "clusters": []} for u in used[:150]] + [{"url": "https://x.example/", "clusters": [{"url": used[150]}]}]}),
                     ("api/v1/archive.json", {"days": [{"items": [{"url": u} for u in used[151:]]}]}),
                     ("data/雷达/抢跑台账.json", {"seen": old, "items": old}),
                     ("data/引擎产物/摘要缓存.json", {"generated_at": None, "feeds": {}, "failures": [], "urls": {"https://alt.example/1": "alt"}, "url_times": {"https://alt.example/1": "2026-01-01T00:00:00"}})):
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AI_NEWS", "AI_RADAR")) and k != "DEEPSEEK_API_KEY"}
        env.update(AI_NEWS_CI="1", AI_NEWS_DATA=str(root / "data/引擎产物/契约"), AI_NEWS_WORK=str(root / "data/引擎产物"), AI_NEWS_RADAR_DATA=str(root / "data/雷达"),
                   TZ="UTC", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")

        def run(script, **more):
            start = time.monotonic()
            r = subprocess.run([sys.executable, "-B", __file__, "--假网站", str(site.port), str(root / script)], env={**env, **more}, capture_output=True, text=True, encoding="utf-8", timeout=120)
            return r, time.monotonic() - start
        cloud = dict(AI_RADAR_CI="1", AI_RADAR_DATA=env["AI_NEWS_RADAR_DATA"])
        first, took = run("雷达/抢跑雷达.py", **cloud)
        check("雷达正常收工", first.returncode == 0, first.stderr[-600:])
        ledger = json.loads((root / "data/雷达/抢跑台账.json").read_text(encoding="utf-8"))
        items = ledger["items"]
        titles = [v["title"] for v in items.values()]
        count = Counter(t[1:].split("] ")[0] for t in titles if t.startswith("["))
        check("新旧来源都有条目", all(count[n] for n in ("OpenAI", "Handelsblatt-Schlagzeilen", "Spiegel-Netzwelt", "NZZ-Wirtschaft", "SakanaAI", "Claude.dev", RETAIL, GEO)), count.most_common(5))
        check("别的几路也都有", {"官方博客", "中国实验室", "arXiv论文", "GitHub代码", "HFPapers", "HN热议", "HuggingFace模型"} <= {v["src"] for v in items.values()})
        check("403、502、空的、网页、卡住的、半截的：只丢自己那一路", not any(count[n] for n in ("Tech.eu", "Sifted", "MarkTechPost", "TechCrunch-AI", "LatentSpace", "404Media", "Newcomer")) and count["The Decoder"] == 3, count["The Decoder"])
        check("日志里说得出哪几路没抓到、哪几路是空的", all(f"  {n}RSS 失手:" in first.stdout for n in ("Tech.eu", "TechCrunch-AI", "LatentSpace", "Newcomer"))
              and all(f"  {n}RSS 打开了，没有条目" in first.stdout for n in ("Sifted", "MarkTechPost", "404Media")), first.stdout[:500])
        check(f"台账封在 {R.LEDGER_MAX} 条，页面上还在用的一条没丢", len(items) == len(ledger["seen"]) == R.LEDGER_MAX and all(R.ledger_key(u) in items for u in used), (len(items), len(ledger["seen"])))
        check("先写临时文件再换名，没留下半截的", not list(root.rglob("*.tmp")))
        check("输出落在数据目录，Mac 那两步没跑", (root / "data/雷达/雷达输出").is_dir() and not list((root / "雷达").glob("*.跑过")) and "CI 模式" in first.stdout)
        second, _ = run("雷达/抢跑雷达.py", **cloud)
        again = json.loads((root / "data/雷达/抢跑台账.json").read_text(encoding="utf-8"))["items"]
        check("马上再跑一遍：没有新条目，也没有重复", "去重后新信号 0 条" in second.stdout and list(again) == list(items), second.stdout[-300:])

        r, took2 = run("引擎/摘要抓取器.py")
        check("摘要正常收工", r.returncode == 0, r.stderr[-600:])
        cache = json.loads((root / "data/引擎产物/摘要缓存.json").read_text(encoding="utf-8"))
        text = lambda n: [cache["urls"].get(v["url"]) for v in items.values() if v["title"].startswith(f"[{n}] ")]
        check("综合大报：只留三天内的导语，每条最多 200 个字符，不带全文",
              [bool(t) for t in text("Handelsblatt-Schlagzeilen")] == [True, True, True, False, False] and all(len(t) <= 200 and t.startswith("Der Vorspann") for t in text("Handelsblatt-Schlagzeilen") if t), text("Handelsblatt-Schlagzeilen"))
        check("新接的博客同样 200 封顶，原来那些还是 1500", {len(t) <= 200 for t in text("Databricks") if t} == {True} and max(len(t or "") for t in text("OpenAI")) == 1500)
        check("没过标题闸的、检索桥的，都不留摘要", "Vorspann" not in json.dumps([v for k, v in cache["urls"].items() if k not in {i["url"] for i in items.values()}]) and not any(text(RETAIL)))
        check("停用的来源不去抓", not any(n in r.stdout for n in ("通义Qwen博客", "OpenAI Skills动态", "Bosch新闻室")))
        check("过期的旧摘要清掉了，没抓到的记在 failures 里", "https://alt.example/1" not in cache["urls"] and any("Tech.eu" in x for x in cache["failures"]), cache["failures"])
        print(f"  （雷达 {took:.0f} 秒，摘要 {took2:.0f} 秒）")
        r, _ = run("引擎/摘要抓取器.py")
        check("再跑一遍：没变的那路沿用旧摘要，条数不变", "OpenAI: 304" in r.stdout and json.loads((root / "data/引擎产物/摘要缓存.json").read_text(encoding="utf-8"))["urls"] == cache["urls"], r.stdout[:200])

        site.pages, site.default = {}, lambda url: None
        before = (root / "data/雷达/抢跑台账.json").read_bytes()
        r, _ = run("雷达/抢跑雷达.py", **cloud)
        check("一条都没抓到：报错收场，台账不动", r.returncode == 1 and "一条都没抓到" in r.stderr and (root / "data/雷达/抢跑台账.json").read_bytes() == before, (r.returncode, r.stderr[-200:]))
        site.pages, site.default = fake_world(R)

        (root / "data/精选库.json").write_text("坏的", encoding="utf-8")
        (root / "data/雷达/抢跑台账.json").write_text(json.dumps({"seen": old, "items": old}), encoding="utf-8")
        third, _ = run("雷达/抢跑雷达.py", **cloud)
        ledger = json.loads((root / "data/雷达/抢跑台账.json").read_text(encoding="utf-8"))
        check("页面数据读不出来：照常收工，这一轮一条不删", third.returncode == 0 and "这一轮台账不删旧的" in third.stdout and set(old) < set(ledger["items"]) and set(old) < set(ledger["seen"]), third.stdout[-300:])
        (root / "data/雷达/抢跑台账.json").write_text("坏的", encoding="utf-8")
        r, _ = run("引擎/摘要抓取器.py")
        check("台账读不出来：摘要那一步照常收工，只是不留新导语", r.returncode == 0 and "这一轮不留导语" in r.stdout, r.stdout[-300:] + r.stderr[-300:])


def compare(R, path):
    section(f"和 {path} 对照")
    other = load(path, "另一份雷达")
    for k in ("RSS_FEEDS", "HTML_CHANNELS", "GENERAL_NEWS_SOURCES", "WIDE_SOURCES", "CN_HF_AUTHORS", "GH_ORGS"):
        check(f"{k} 一样", getattr(R, k) == getattr(other, k))
    check("停用名单一样", set(R.DISABLED_SOURCES) == set(other.DISABLED_SOURCES), set(R.DISABLED_SOURCES) ^ set(other.DISABLED_SOURCES))
    same = lambda a, b: (a.pattern, a.flags) == (b.pattern, b.flags)
    for k in ("HOT_WORDS", "BIG_RE", "GENERAL_AI_WORDS", "_MKT_NOISE", "GNEWS_TICKER", "_GNEWS_PUBLISHER_TAIL", "_WIDE_STRONG"):
        check(f"{k} 一样", same(getattr(R, k), getattr(other, k)))
    a, b = R.GNEWS_TITLE_GATES, other.GNEWS_TITLE_GATES
    check("每座桥的标题闸一样", set(a) == set(b) and all(same(a[n][0], b[n][0]) and a[n][1] == b[n][1] for n in a) and set(R.GNEWS_NOISE) == set(other.GNEWS_NOISE))
    titles = [t for keep, drop in GATES.values() for t in keep + drop]
    diff = [(n, t) for n, _, _ in R.RSS_FEEDS for t in titles if R.rss_title_ok(n, t) != other.rss_title_ok(n, t)]
    check(f"{len(R.RSS_FEEDS)} 路 × {len(titles)} 条标题，两份判得一样", not diff, diff[:3])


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
    test_lists(R), test_gates(R), test_parse(R), test_fetch(R, site), test_rss(R, site), test_after(R), test_cloud(R, site)
    if sys.argv[1:2] == ["--对照"]:
        compare(R, sys.argv[2])
    print(f"\n{'全过' if not bad else f'{len(bad)} 条没过：' + '；'.join(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
