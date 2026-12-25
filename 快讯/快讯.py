#!/usr/bin/env python3
# 快讯 —— 一天多次，自动把新消息的标题放上网。只放原文标题、来源、时间、链接；不写摘要，不翻译，不用模型，不用钥匙
#
# 一条消息怎么走：
#   跑一次  live.yml 定时做（排的是每小时，GitHub 常常晚到）：抓「快的那一批」来源 → 把关 → 并进数据分支 live-data → 网上该变了才叫 pages-deploy 部署一次
#   拼      pages-deploy.yml 每次部署都做：把 main 的页面和数据分支里最新的快讯拼在一起，写出 api/v1/live.json、live.xml 和首页小块的 assets/live-data.js
# 数据和开关都在 live-data 分支，不往 main 提交，所以挡不住每天的正式稿。
# 开关是那个分支里的 开关.txt，第一行写「开」或「停」。没有这个分支、没有这个文件，都当「停」。
#
#   python3 快讯/快讯.py 开 | 停 | 退回 | 撤下 '网址' | 清空    网址两边加引号。在 GitHub 网页上点也一样：Actions → live → Run workflow
#   python3 快讯/快讯.py 看                                     列出现在该在网上的条目，什么都不写
# 出错宁可少放，不许放错。改完跑一遍：python3 快讯/单元测试.py
import collections, contextlib, email.utils, hashlib, html, json, os, random, re, signal, subprocess, sys, time
import unicodedata, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, d) for d in ("雷达", "引擎", "快讯")]
import 抢跑雷达 as radar
import 同一件事 as same
from 共用 import brand_violation, url_id, versions_of
from 发布链 import CI_BOT_EMAIL, CI_BOT_NAME, SITE_DOMAIN

# ---------- 几个数 ----------
BRANCH = "live-data"
SITE = "https://" + SITE_DOMAIN
WINDOW_H = 72               # 放最近几小时的
SITE_EVERY = 3600           # 同一家网站，两次请求至少隔几秒：一小时最多问一次，失败了也不重试
WAIT_MAX = 900              # 离满一小时只差这么几秒以内，就等一等再抓；差得多就算了，下一轮再说
FETCH_LIMIT = 240           # 全部来源一共最多抓几秒
TIMEOUT = 25                # 一个网址最多等几秒
GOOD_SHARE = 0.5            # 答得上来的不到这个比例，这一轮不算数
PER_SITE = 10               # 72 小时里，一家最多占几条
PARSE_LIMIT = 10            # 一家的订阅源最多读几秒（真的最多 0.04 秒）
FLOOD = 25                  # 一家一次新来的多过这么多条，就是它自己不对劲：只丢这一家的（真数据里，一家 72 小时最多 19 条）
JAM = 8                     # 一家新来的里，这么多条的发布时间挤在十分钟里，这一堆不收：多半是旧文章刚换了日期（真数据里一家十分钟最多 6 条；例外只有 OpenAI 威胁报告的子页，9 条）
FLOOD_ALL = (30, 12)        # 别家加起来多过 30 + 12 × 距上次成功的小时数：整个停下（最忙的两天，隔 4 小时最多新 38 条，隔 12 小时 60 条；来源齐了估计再多七成）
FAILS_MAX = 3               # 连着几次没更新成就停下来
QUIET_H = 12                # 开着，却这么多小时没更新过：部署的时候提醒一句
DEPLOY_EVERY = 3600         # 两次部署至少隔几秒
SETTLE = 720                # 停、撤下、退回以后，守着网上看它变了没有，最多几秒
KEEP_DAYS = 14              # 刷屏时挡下的，几天内不收
SEEN_DAYS = 30              # 见过的文章，多少天没再看见就忘。看见的日子一周才记一次，所以会早忘一两周。人撤下的不在此列，一直记着
REREAD_DAYS = 7             # 来源一直说「没变」的，隔几天也整份读一遍：见过的还在不在，读了才知道
TITLE = (12, 220)           # 标题太短、太长都不放


# ---------- 快的那一批来源 ----------
# 网址在雷达的清单里（RSS_FEEDS），这里只点名，再补上对外要写的：真名、国家、语言、文章该在哪个域名上。
#   europa  算不算「欧洲」：欧洲各国的媒体、欧盟机构算；面向全球的英文媒体和大厂不算，除非标题讲的就是欧洲（见 EUROPE）
#   kind    报＝什么都报，标题里要明说 AI；专＝专讲 AI 的栏目，放宽一点；企＝公司新闻室；官＝大厂自己的 AI 博客，不看标题有没有写 AI
#   skip    这家的网址里带这些字样的不要：活动预告、招标、客户案例、理财和管理栏目、写给程序员的博客
#   guests  这家的博客常登客户故事（某某公司用了我们的东西，省了一半时间），要另外挑出来
# 没进来的：Google News 检索桥（给的不是原文网址）、没有发布时间的首页、版本发布流、个人博客、整天发形象稿的新闻室。
Source = collections.namedtuple("Source", "feed name country lang hosts europa kind skip guests", defaults=("报", None, False))
SOURCES = [
    # —— 德国 ——
    Source("heise", "heise online", "DE", "de", ("heise.de",), True, skip=r"^/blog/"),
    Source("t3n", "t3n", "DE", "de", ("t3n.de",), True),
    Source("Golem", "Golem.de", "DE", "de", ("golem.de",), True),
    Source("netzpolitik", "netzpolitik.org", "DE", "de", ("netzpolitik.org",), True),
    Source("Handelsblatt-Schlagzeilen", "Handelsblatt", "DE", "de", ("handelsblatt.com",), True, skip=r"^/unternehmen/management/"),
    Source("Handelsblatt-Unternehmen", "Handelsblatt", "DE", "de", ("handelsblatt.com",), True, skip=r"^/unternehmen/management/"),
    Source("tagesschau", "tagesschau", "DE", "de", ("tagesschau.de",), True),
    Source("tagesschau-Wirtschaft", "tagesschau", "DE", "de", ("tagesschau.de",), True),
    Source("Spiegel-Netzwelt", "DER SPIEGEL", "DE", "de", ("spiegel.de",), True),
    Source("Spiegel-Wirtschaft", "DER SPIEGEL", "DE", "de", ("spiegel.de",), True),
    Source("ZEIT-Digital", "DIE ZEIT", "DE", "de", ("zeit.de",), True),
    Source("ZEIT-Wirtschaft", "DIE ZEIT", "DE", "de", ("zeit.de",), True),
    Source("SZ-Digital", "Süddeutsche Zeitung", "DE", "de", ("sueddeutsche.de", "sz.de"), True),
    Source("SZ-Wirtschaft", "Süddeutsche Zeitung", "DE", "de", ("sueddeutsche.de", "sz.de"), True),
    Source("FAZ财经", "F.A.Z.", "DE", "de", ("faz.net",), True, skip=r"^/aktuell/finanzen/"),
    Source("FAZ-Wirtschaft", "F.A.Z.", "DE", "de", ("faz.net",), True, skip=r"^/aktuell/finanzen/"),
    Source("WiWo-Technologie", "WirtschaftsWoche", "DE", "de", ("wiwo.de",), True),
    Source("WiWo-Unternehmen", "WirtschaftsWoche", "DE", "de", ("wiwo.de",), True),
    Source("ManagerMagazin-Unternehmen", "manager magazin", "DE", "de", ("manager-magazin.de",), True),
    Source("Horizont", "HORIZONT", "DE", "de", ("horizont.net",), True),
    Source("onlinemarketing.de", "OnlineMarketing.de", "DE", "de", ("onlinemarketing.de",), True, skip=r"^/cases/"),
    Source("OMR", "OMR", "DE", "de", ("omr.com",), True),
    Source("AlgorithmWatch", "AlgorithmWatch", "DE", "en", ("algorithmwatch.org",), True),
    # —— 奥地利、瑞士、法国、西班牙，欧盟机构，专讲欧洲创投的媒体 ——
    Source("DerStandard-Web", "DER STANDARD", "AT", "de", ("derstandard.at", "derstandard.de"), True),
    Source("DerStandard-Wirtschaft", "DER STANDARD", "AT", "de", ("derstandard.at", "derstandard.de"), True),
    Source("NZZ-Technologie", "NZZ", "CH", "de", ("nzz.ch",), True),
    Source("NZZ-Wirtschaft", "NZZ", "CH", "de", ("nzz.ch",), True),
    Source("LeMonde-Pixels", "Le Monde", "FR", "fr", ("lemonde.fr",), True),
    Source("ElPais-Tecnologia", "EL PAÍS", "ES", "es", ("elpais.com",), True),
    Source("EU数字战略", "European Commission", "EU", "en", ("europa.eu",), True, skip=r"/(?:events|funding|calls?|jobs)/"),
    Source("Tech.eu", "Tech.eu", "EU", "en", ("tech.eu",), True),
    Source("Sifted", "Sifted", "GB", "en", ("sifted.eu",), True),
    # —— 大厂官方 ——
    Source("OpenAI", "OpenAI", "US", "en", ("openai.com",), False, "官", r"/customer-stories/|/academy/", True),
    Source("DeepMind", "Google DeepMind", "GB", "en", ("deepmind.google", "blog.google"), False, "官"),
    Source("Google AI", "Google", "US", "en", ("blog.google",), False, "企"),
    Source("微软AI", "Microsoft", "US", "en", ("microsoft.com",), False, "企", r"/features/|/signal/", True),
    Source("AppleNewsroom", "Apple", "US", "en", ("apple.com",), False, "企"),
    # —— 主要英文媒体（The Decoder 在德国、TNW 在荷兰，写给全世界看）——
    Source("The Decoder", "The Decoder", "DE", "en", ("the-decoder.com",), False, "专"),
    Source("TNW", "TNW", "NL", "en", ("thenextweb.com",), False),
    Source("TheRegister", "The Register", "GB", "en", ("theregister.com",), False),
    Source("FT-Technology", "Financial Times", "GB", "en", ("ft.com",), False),
    Source("TechCrunch-AI", "TechCrunch", "US", "en", ("techcrunch.com",), False, "专"),
    Source("TheVerge-AI", "The Verge", "US", "en", ("theverge.com",), False, "专"),
    Source("ArsTechnica-AI", "Ars Technica", "US", "en", ("arstechnica.com",), False, "专"),
    Source("MIT科技评论AI", "MIT Technology Review", "US", "en", ("technologyreview.com",), False, "专"),
    Source("404Media", "404 Media", "US", "en", ("404media.co",), False),
]
BY_FEED = {s.feed: s for s in SOURCES}
FEED_URL = {name: url for name, url, _ in radar.RSS_FEEDS if name not in radar.DISABLED_SOURCES}


def lanes():
    """能问的：[(Source, 订阅源网址)]。雷达清单里没有、或者停用了的，跳过。"""
    return [(s, FEED_URL[s.feed]) for s in SOURCES if s.feed in FEED_URL]


# ---------- 时间 ----------
def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def when(s):
    """我们自己写的时间 → UTC 时刻；不是这个写法就是 None。"""
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def utcnow():
    return datetime.now(timezone.utc).replace(microsecond=0)


_ZONE = {"MEZ": "+0100", "CET": "+0100", "MESZ": "+0200", "CEST": "+0200"}
_ZONED = re.compile(r"\s(?:[+-]\d{4}|UTC?|GMT|Z|[ECMP][SD]T)$")


def sure_date(raw):
    """订阅源里的发布时间 → 带时区的 ISO 串；说不准的返回空的。
    只有日期没有钟点（或者写成零点整）、没写时区、认不出来的，都算说不准。"""
    s = re.sub(r"\b(MEZ|CET|MESZ|CEST)\b", lambda m: _ZONE[m.group(1)], " ".join(html.unescape(raw or "").split()))
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        s = re.sub(r"([+-]\d\d):(\d\d)$", r"\1\2", s)
        got = email.utils.parsedate_tz(s) if _ZONED.search(s) else None      # 没写时区、不认识的时区名，标准库会当成 UTC，差几小时
        if not got:
            return ""
        try:
            d = datetime(*got[:6], tzinfo=timezone(timedelta(seconds=got[9])))
        except (ValueError, OverflowError):
            return ""
    if d.tzinfo is None or not (d.hour or d.minute or d.second):
        return ""
    try:
        return d.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        return ""


# ---------- 解析 ----------
_ENTRY = re.compile(r"<(item|entry)\b[^>]*>|</(item|entry)\s*>")
_KNOWN = re.compile(r"<(?:title|link|guid|category|dc:creator|dc:type|author|name|prefix|description|summary|(?:\w+:)?(?:pubDate|published|issued|date|updated|modified))\b")
_END = re.compile(r"</(?:rss|feed|(?:\w+:)?RDF)\s*>", re.I)
_DATES = [re.compile(rf"<(?:\w+:)?(?:{tag})\b[^>]*>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</", re.S)
          for tag in ("pubDate", "published|issued", "date", "updated|modified")]
_ANY_DATE = re.compile(r"<((?:\w+:)?(?:pubDate|published|issued|date|updated|modified))\b[^>]*>.*?</\1\s*>", re.S)
_ATOM_LINK = re.compile(r"<link\b([^>]*)>")
_LABEL = r"<(?:category|dc:creator|dc:type|author|name|prefix)\b[^>]*?(?:term=[\"']|>)\s*(?:<!\[CDATA\[)?\s*"
_FILED_AI = re.compile(_LABEL + r"(?:Artificial[ -]Intelligence|AI|KI|IA|K(?:ü|ue)nstliche[ -]Intelligenz|Intelligence artificielle"      # 这家自己归在 AI 栏
                       r"|Inteligencia artificial|Generative AI|Machine[ -]Learning)\s*(?:\]\]>|[\"'<])", re.I)
_PAID = re.compile(_LABEL + r"(?:Anzeige(?=\s*(?:\]\]>|[\"'<:]))|Advertorial|Sponsored|Sponsor(?:ed)? (?:Post|Content)|Partner[- ]?(?:Content|Inhalt)|Promotion|Werbung"      # 这家自己标了是广告
                   r"|Publireportage|Customer Stor(?:y|ies)|MIT Technology Review Insights)\b"
                   r"|custom content arm|This content was (?:produced|provided|paid)|is a sponsored (?:post|article)|Dies ist ein bezahlter"
                   r"|bezahlte Partnerschaft|entgeltliche Einschaltung|contenu (?:sponsorisé|proposé par)", re.I)


def tidy(entry):
    """一条 <item> / <entry>，交给雷达的 parse_feed 之前先理顺：
    发布时间只留一个，先认「发布」再认「更新」，说不准的抹掉；Atom 的链接只留指向文章的那个。"""
    raw = next((m.group(1) for m in (r.search(entry) for r in _DATES) if m), "")
    atom = entry.startswith("<entry")
    body, date = _ANY_DATE.sub("", entry), sure_date(raw)
    more = (f"<published>{date}</published>" if atom else f"<pubDate>{date}</pubDate>") if date else ""
    if atom:
        links = [a for a in _ATOM_LINK.findall(body) if re.search(r"""rel=["']alternate["']""", a) or "rel=" not in a]
        href = next((m.group(1) for m in (re.search(r"""href=["']([^"']+)["']""", a) for a in links) if m), "")
        body = _ATOM_LINK.sub("", body)
        more += f'<link href="{href}"/>' if href else ""
    elif not re.search(r"<link>\s*(?:<!\[CDATA\[)?\s*http", body):      # 有的 RSS 只在 guid 里写网址
        guid = re.search(r"<guid\b(?![^>]*isPermaLink=[\"']false)[^>]*>\s*(?:<!\[CDATA\[)?\s*(https?://[^\s<\]]+)", body)
        more += f"<link>{guid.group(1)}</link>" if guid else ""
    end = body.rindex("</")
    return body[:end] + more + body[end:]


def entries(text):
    """订阅源里的一条一条。一个开头配一个结尾，配不上的抛 ValueError。
    同一条里标签开了几百次、注释只开不关的也不收：后面是一个开头找一遍结尾，找不到就越读越慢，一家就能拖死整轮。"""
    out, start = [], None
    if text.count("<!--") > text.count("-->") + 20:
        raise ValueError("注释没闭合")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for m in _ENTRY.finditer(text):
        if bool(m.group(1)) == (start is not None):
            raise ValueError("标签没闭合")
        if m.group(1):
            start = m.start()
        else:
            out.append(text[start:m.end()])
            start = None
            if len(_KNOWN.findall(out[-1])) > 300:          # 真的最多几十个
                raise ValueError("标签没闭合")
    if start is not None:
        raise ValueError("标签没闭合")
    return out


def read_feed(feed, text):
    """订阅源 → [{title, url, pub（UTC 时刻或 None）, lead, paid, filed}]。半截的、不是订阅源的，抛 ValueError：这一家这一轮不算。"""
    if not _END.search(text[-3000:]):
        raise ValueError("没收全，或者不是订阅源")
    found = entries(re.sub(r"\s+", " ", text))[:radar.ENTRIES_MAX]      # 一长串空白也会越读越慢，先收成一个
    if not found:
        raise ValueError("一条都没有")
    rows = radar.parse_feed(feed, "\n".join(map(tidy, found)))
    if len(rows) != len(found):
        raise ValueError("条数对不上")
    return [dict(title=_WALL.sub("", words(t)), url=clean_url(u), pub=dt, lead=words(lead), paid=bool(_PAID.search(e)), filed=bool(_FILED_AI.search(e)))
            for (t, u, dt, lead), e in zip(rows, found)]


_WALL = re.compile(r"^(?:\((?:g|S|Z|F|SZ|NZZ)?\+\)|(?:heise|SPIEGEL|t3n)\s?\+\s*[|:]|SZ[ -]?Plus:)\s*")      # 标题前头的付费墙记号，不是标题
_FORMAT = re.compile(r"</?(span|font|b|i|em|strong|u|s|sup|sub|small|mark|abbr|nobr|wbr|br|p)\b[^<>]*>", re.I)


def words(s):
    """标题 → 一行干净的文字。实体还原（&amp;amp; 这种包了两三层的也拆开）；加粗、斜体这类排版标签去掉；
    别的网页代码原样留着，当文字看待，往外写的时候再转义。看不见的字符、能把文字倒过来显示的控制符都不要。"""
    s = re.sub(r"<!\[CDATA\[|\]\]>", "", s or "")
    for _ in range(3):
        more = html.unescape(s)
        if more == s:
            break
        s = more
    s = _FORMAT.sub(lambda m: " " if m.group(1).lower() in ("br", "p") else "", s)
    out, marks = [], 0
    for c in unicodedata.normalize("NFC", s):
        kind = unicodedata.category(c)
        marks = marks + 1 if kind in ("Mn", "Me") else 0
        if c.isspace():
            out.append(" ")
        elif kind not in ("Cc", "Cf", "Cs", "Co", "Cn") and marks < 3:     # 叠一串音标的，只留头两个；Cn 里的 U+FFFF 会弄坏整份 XML
            out.append(c)
    return " ".join("".join(out).split())


_TRACK = re.compile(r"^(?:utm_\w+|wt_\w+|at_\w+|xtor|ref|rss|source|cmpid?|cid|fbclid|gclid|mc_[ce]id|ns_\w+|partner|feed|ftag|smid)$", re.I)


def clean_url(u):
    """去掉跟踪参数和 # 后面的尾巴。拼不出正经网址的返回空的。"""
    u = html.unescape(html.unescape((u or "").strip()))
    if re.search(r"[\s<>\"'`\\{}|^]", u) or not u.isascii():
        return ""
    try:
        p = urllib.parse.urlsplit(u)
        if p.scheme.lower() not in ("http", "https") or not p.hostname or p.username or p.password or p.port not in (None, 80, 443):
            return ""
    except ValueError:
        return ""
    keep = "&".join(q for q in p.query.split("&") if q and not _TRACK.match(q.split("=")[0]))
    return urllib.parse.urlunsplit((p.scheme.lower(), p.hostname, p.path, keep, ""))


# ---------- 把关 ----------
# AI 的词表用雷达那一份。芯片、机房、机器人、英伟达可以是别的新闻，单独出现不算数；
# 这家自己把它归在 AI 栏里的，除了芯片，别的就算。agent 只在 AI 栏里认：大报里的 agent 多半是间谍、经纪人。
WEAK = re.compile(r"\b(?:Chips?|GPUs?|Bots?)\b|Chipmaker|Halbleiter|Rechenzentr|Datenzentr|data ?cent(?:er|re)|centros? de datos"
                  r"|Supercomputer|Robot(?:er|ics?|axis?)?|Nvidia", re.I)
_IN_AI = re.compile(r"\b(?:agents?|Agenten|agentes|bots?|GPUs?|models?|Modelle?|Nvidia|Muses?)\b|Robot|Rechenzentr|data ?cent(?:er|re)|centros? de datos|Supercomputer", re.I)
# 带着 AI 两个字，说的却不是 AI：头衔（KI-Expertin: Social Media ist …）、套话（for the AI age）、软件名。判之前先抹掉
_SAYS = re.compile(r"^(?:KI|AI)-(?:Expert(?:e|in|en)|Unternehmer(?:in)?)\b[^:]{0,30}:|\b(?:for|in) the (?:AI|agentic) (?:age|era)\b|\bim (?:KI-Zeitalter|Zeitalter (?:der|von) (?:KI|Künstliche[rn]? Intelligenz))\b"
                   r"|\bà l['’]ère de l['’]IA\b|\ben la era de la IA\b|\bServiceNow AI Platform\b|\b(?:[\w]+-)*(?:AI|KI|Copilot|Siri)-(?:Button|Knopf|Taste)\b", re.I)
# 归在 AI 栏里的，收购、上亿的融资、换 CEO 也算，标题没写 AI 也放。多大算大：一亿起
_SUM = r"(?:[$€£] ?(?:\d{3,}(?:[.,]\d+)? ?(?:M|million)\b|\d[\d.,]* ?(?:B|bn|billion|tn|trillion)\b)|\b\d{3,} (?:Millionen|Mio|million)\b|\b\d[\d.,]* (?:Milliarden?|Mrd|billion)\b)"
_DEAL = re.compile(rf"\bacquir(?:es?|ed|ing)\b|(?<!customer )(?<!user )(?<!data )\bacquisition\b|\b(?:buys|is buying|(?:agrees|plans|wants|set|talks|deal) to buy) (?-i:[A-Z])|\bto buy\b.*{_SUM}|\bkauft (?-i:[A-ZÄÖÜ])|\b(?:übernimmt|übernehmen|Übernahme)\b"
                   rf"|\b(?:rais(?:es|ed|ing)|rounds?|funding|valu(?:ed|ation)|invests?|Finanzierung\w*|Bewertung|investiert|sammelt)\b.*{_SUM}|{_SUM}.*\b(?:rounds?|funding|valuation|Finanzierung\w*|Bewertung)\b"
                   r"|\b(?:names|appoints|hires|taps)\b.*\b(?:CEO|chief executive)\b|\b(?:new|interim|neue[rn]?) (?:CEO|chief executive)\b|\b(?:CEO|chief executive)\b.*\b(?:steps? down|resigns?|is out|ousted|departs?|quits|tritt)\b", re.I)
# 标题没写 AI、说的却是 AI 圈大事的名字。只写在这里，不动两个仓共用的那张词表
NAMES = re.compile(
    r"\bHugging[ -]?Face\b|\bNano Banana\b|\bNvidias?\b(?=.*\bVera[ -]Rubin\b)|\bVera[ -]Rubin\b(?=.*\bNvidias?\b)|\bKimi\b(?! (?:Räikkönen|Raikkonen|Antonelli))|\bNscale\b|\bNebius\b|\bCerebras\b|\bNeura Robotics\b|\bManus\b|\bCharacter\.ai\b|\bModelltraining|\bTrainingsdaten\b|\btraining data\b|\bAscend[ -]?\d|\bHuaweis?\b.*\bAscend\b"
    r"|\b(?:Altman|Amodei|Arthur Mensch|Andrulis|Hassabis|Sutskever|Murati|LeCun|Suleyman|Yoshua Bengio|Geoffrey Hinton)s?\b|\bStargate\b(?!.*(?:\bSerie|\bseries\b|\bFilm|\bSG-?1\b|\bAtlantis\b))"
    r"|\bDigital(?:er|en|e)?[ -]Omnibus\b|\bHochrisiko|\bGiga(?:factor(?:y|ies)|fabrik(?:en)?)\b(?=.*\bEU\b)|\bEU\b(?=.*\bGiga(?:factor(?:y|ies)|fabrik(?:en)?)\b)"
    r"|\bMuses?\b(?=.*\bMetas?\b)|\bMetas?\b(?=.*\bMuses?\b)|(?-i:\bLe Chat\b|\bLovable\b)"
    r"|\bMuse\b(?=.*(?:\bNutzer|\busers?\b|\bApps?\b|Chat))|\b(?:knowledge|coding|shopping|browser|voice|rogue|personal)[- ]agent(?:s|en)?\b|\bagents? hacked\b|\b(?:Agenten|agent)[- ](?:Framework|Schwarm|Schwärme|Flotte|fleet|swarm)|\bworld models?\b|\bWeltmodelle?\b|\bvibe[- ]?cod|\bopen[- ]weights?\b|\b(?:embedding|foundation|frontier|multimodal) models?\b|\bsuper intelligence\b"
    r"|\b(?:Qwen|Llama|Gemma|Grok|GLM|Ernie|DeepSeek)-?[\dV]|Killer-?[Rr]obot|autonome[nr]? Waffen|autonomous weapons|(?-i:\b[A-Z][a-z]+AI\b)", re.I)
# 这几样单说不算，还要搭上别的：芯片公司、芯片出口、AI 眼镜要有大事的字眼（英伟达在欧洲做什么也算）；自动驾驶出租车、几十亿的机房要在欧洲
_CHIPS = re.compile(r"\bNvidias?\b|\bJensen Huang|\bASMLs?\b|\bMeta-(?:Smart-?)?Brillen?\b|Lithogra(?:f|ph)ie|(?:Chip|Halbleiter)-?(?:export|embargo|kontroll)|\bpuces\b|\bchip-?(?:exports?|sales|curbs?|verbod|export)\b"
                    r"|\bUS-Export(?:kontroll|beschränk|regeln|verbot)|\bUS export (?:controls?|curbs?)", re.I)
_BIG = re.compile(r"\bEU\b|Europ|Kommission|Commission|Kartell|Übernahme|übernehmen|übernimmt|\bkauf(?:t|en)\b|acqui(?:re|si)|takeover|antitrust|export|Verbot|verbiet|untersag|\bban(?:s|ned)?\b|\bChina|chinesisch|\bChinese\b|\bChine\b"
                  r"|Kongress|Congress|Senat|Anklage|angeklagt|indict|Schmuggel|smuggl|Nachfolge|succession|successor|Rücktritt|tritt\b.*\b(?:ab|zurück)\b|steps? down|vor dem (?:Aus|Ende)|\bals (?:CEO|Chef)|Abschied|Rückkehr|Umsatz|Quartal|Rekord|Prognose|revenue|earnings|Milliarde|\bbillion|\$[\d.]+ ?(?:B|bn)\b|\bmilliard|\bNiederl|\bNederland"
                  r"|Skandal|scandal|Affäre|\baffair|Spionage|espionage|Sanktion|sanction|ermittel|Ermittlung|investigat|Staatsanwalt|prosecutor|Minister|Armee|\bArmy\b|Trump|US-Regierung|White House", re.I)
_CARS = re.compile(r"Robo-?taxi|\bWaymo\b|fahrerlose[nrs]? (?:Tax|Auto|Fahrzeug)|\bautonome[nrsm]? (?:Fahr|Testfahr|System|Tax|Auto)|driverless (?:cars?|taxis?)|self-driving"
                   r"|(?:fahrerlose|selbstfahrende|\bautonome)[nrsm]? (?:Shuttle|(?:Klein|Mini|Linien|Elektro|Stadt|E-)?bus(?:se[ns]?)?\b)|(?:driverless|autonomous) (?:shuttle|(?:mini)?bus(?:es)?\b)", re.I)      # 小巴
_HALLS = re.compile(r"(?:Rechenzentr|Datenzentr|data ?cent(?:er|re)|centres? de données).*(?:Milliard|billion|Gigawatt|\bGW\b)|(?:Milliard|billion|Gigawatt|\bGW\b).*(?:Rechenzentr|Datenzentr|data ?cent(?:er|re)|centres? de données)", re.I)
_SHOP = re.compile(r"Grafikkarte|GeForce|\bRTX\b|Treiber|\bdrivers?\b|\bGam(?:ing|er|e)|\bSpiele?\b|\bim Test\b|\bNotebook|\bLaptop|Aktien?\b|Aktienkurs|\bstocks?\b|\bshares?\b|\bKurs(?:e|sturz|sprung|ziel)?\b", re.I)      # 显卡、游戏、股价


def named(title):
    """标题没写 AI，说的却是 AI 圈的大事。"""
    near = EUROPE.search(title)
    more = _CHIPS.search(title) and (_BIG.search(title) or near and "Nvidia" in title) or near and (_CARS.search(title) or _HALLS.search(title))
    return bool(NAMES.search(title) or more and not _SHOP.search(title))


MARK = r"(?:Anzeige|Werbung|Sponsored|Gesponsert|Sponsor(?:ed)? (?:Post|Content|Feature)|Advertorial|Promotion|Paid (?:Post|Content)|Partner(?:inhalt|beitrag|[- ]?content)" \
       r"|Publir[ée]dactionnel|Contenu (?:sponsoris[ée]|partenaire)|Contenido patrocinado|Publicit[ée]|Patrocinado|Publireporta(?:g|j)e)"
AD = re.compile(rf"^\W*{MARK}(?:\s*[:|\]\)–—]|\s+-\s)|[\[\(](?:{MARK}|Ad)[\]\)]", re.I)
_N = r"(?:\d{1,2}|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf)"
RULES = [(why, re.compile(rule, re.I)) for why, rule in (
    ("活动或课程",
     r"\b(?:heise|iX|c['’]t|golem|t3n)[- ]?(?:Angebot|Workshop|Webinar|Academy|Akademie|Shop|Kiosk|Sonderheft)|Karrierewelt|\bWebinar|\bWorkshops?\b"
     r"|Online-?(?:Konferenz|Kurs|Schulung|Seminar)|Videokurs|Masterclass|Lehrgang|Weiterbildung(?:en)?\b|\bSchulung|Frühbucher|Early[- ]Bird|Call for (?:Papers|Proposals|Speakers|Tenders)"
     r"|^iX\b.*\b(?:Guide|Special)\b|\bbetterCode\(\)|^S2N\b|\bstorage2day\b|\bdata2day\b|\benterJS\b|\bheise devSec\b|\bsecIT\b|\bMastering AI\b|\bMinds Mastering Machines\b|\bhosts?\b.{0,40}\b(?:summit|conference|hackathon)\b"
     r"|\bVortr(?:ag|äge)\b.{0,60}\beinreichen\b|\bDas Programm (?:der|des|für) .{0,60}\b(?:steht|ist online|ist da)\b|^Join (?:us|our|the|Google|OpenAI|Microsoft)\b|\bAcademy\b"
     r"|\bVortr(?:ag|äge)\b.{0,90}\bgesucht\b|\bheise security Tour\b|^Last Call\b|\bin (?:\d|fünf|drei|vier|sechs) (?:Online-)?Sessions\b|\bFocus Day\b|\bMeet-?up\b|\b(?:bei|by) heise\b|\bDas bietet (?:der|die|das) .{0,40}\b(?:Summit|Konferenz|Kongress|Messe)\b"
     r"|\bTickets?\b|White ?paper|jetzt anmelden|register now|save the date|in eigener Sache|named (?:a|as a) leader|Magic Quadrant|die richtige Wahl (?:ist|sind)\b"
     r"|TechCrunch (?:Disrupt|Founder|All Stage|Sessions)|StrictlyVC|^Roundtables?:|\bAwards? 20\d\d|\b(?:Breakthrough|Excellence|Innovation|Stevie) Awards?\b|\bGewinner\b.{0,40}\bAwards?\b|\bon-?chain\b|\bRealFi\b|\bWeb3\b|exklusive [\w-]+-Insights|YouTube Festival|^404 Media x\b"),
    ("招聘",
     r"\((?:\s*[mwdfxh]\s*[/|,]\s*){1,3}[mwdfxh]\s*\)|\b(?:m/w/d|w/m/d|f/m/d|f/m/x|h/f)\b|Stellen(?:(?:angebote?|anzeigen?|ausschreibung(?:en)?)\s*[:|]|markt)|Job(?:angebot|börse|messe)"
     r"|Trainee|Praktikum|we['’]?re hiring|\b(?:is|are|now) hiring\b|job openings?|offres? d['’]emploi|\brecrutement\b|ofertas? de empleo|join our team"),
    ("博彩",
     r"\bCasinos?\b|Spielbank|Spielhalle|Glücksspiel|Sportwette|\bWett(?:anbieter|quote|tipp|bonus|büro)|Buchmacher|\bLotto|Eurojackpot|Lotterie|\bJackpot|\bPoker|Spielautomat"
     r"|\bgambling\b|\bgamblers?\b|\bbett(?:ing|or)|sportsbook|bookmaker|\bslot machines?\b|paris sportifs|jeux? d['’]argent|loterie|apuesta|\bbingo\b|\broulette\b"
     r"|prediction markets?|Polymarket|Kalshi"),
    ("优惠",
     r"Gutschein|\bRabatt|Coupon|Cashback|Schnäppchen|(?:Spar|Tief|Tiefst|Best|Aktions)preis|Kampfpreis\b|Preissturz|Sonderangebot|Kaufberatung|Preisvergleich|Geschenk(?:idee|tipp)"
     r"|Black[- ]?(?:Friday|Week)|Cyber[- ]?(?:Monday|Week)|Prime[- ]?Da(?:y|ys)|\bim Angebot\b|Bestenliste|Testsieger|\breduziert\b|\bstatt \d[\d.,]*\s?(?:€|Euro)"
     r"|\d\s?(?:%|Prozent|percent|pour cent|por ciento|€|Euro)\s*(?:Rabatt|günstiger|billiger|reduziert|sparen|off\b|discount|de réduction|de descuento)"
     r"|(?:bis zu|up to|jusqu['’]à|hasta)\s*\d+\s?(?:%|Prozent|percent)\s*(?:sparen|off\b|Rabatt|de réduction|de descuento)"
     r"|\b(?:best|top|today['’]s|early|holiday|weekend|amazon|tech|laptop)\s+(?:[\w-]+\s+){0,3}deals\b|\bdeals? of the (?:day|week)\b|\bon sale\b|\bgift (?:guides?|ideas?)\b"
     r"|\bpromo codes?\b|\bdiscount (?:codes?|on|for|deal)\b|\b(?:big|huge|steep|massive|at an?) discounts?\b|\blifetime (?:access|subscription|licen[cs]e|deal)\b|\bbons? plans?\b|code promo|en promo(?:tion)?\b|\bsoldes\b|\bofertas?\b|\brebajas\b|\bchollos?\b"
     r"|\bDie (?:\d+ )?besten\b.*\b(?:Laptops?|Notebooks?|Kopfhörer|Smartphones?|Tablets?|Monitore|Drucker|Saugroboter|Geschenke)\b"),
    ("荐股",
     r"\bAktien?\s*[:–-]|^Aktien\b|^Börsen?\s*[:|]|\b(?:Asiens|Europas|Amerikas) Börsen\b|Aktien (?:dieser|dieses)|Kursgewinner|S&P 500|Geldanlage|Aktien(?:tipp|markt|kauf|anlage|check|analyse)|Musterdepot|\bDepot\b|Zukunftsdepot|Anlage(?:strategie|tipp|idee)|(?:Wie|So|Was|Warum) Anleger"
     r"|Kursziel|Dividende|\bDAX\b(?!-(?:Konzern|Unternehmen|Chef|Vorst|Riese))|\bETFs?\b|Dow Jones|\bNasdaq\b|\b(?:Nikkei|Kospi|Topix|Hang Seng|MDAX|SDAX|TecDAX|Euro ?Stoxx)\b|Marktbericht|Börsen-?Ticker|^Wall Street|\b(?:an|von) der Wall Street|(?:Bitcoin|Krypto)[- ]?Kurs|price target|stocks? to (?:buy|watch)|cours de bourse|cotización"),
    ("攻略或清单，不是新闻",
     r"\b(?:so|wie|was|worauf|warum|wann|welche[ns]?) (?:\w+ ){0,2}(?-i:Sie|Ihnen)\b|\b(?:so|wie|was|worauf) (?:\w+ ){0,2}man\b|\bwissen (?:muss|müssen|sollten?)\b|\b(?:wirklich|jetzt|dagegen|und was) hilft\b"
     r"|Schritt für Schritt|\bAnleitung|\bLeitfaden|\bCheckliste|\b(?:einfach|kurz) erklärt\b|\bzum Selb(?:st|er)\w+|\bTeil \d+\b|\bEaster Eggs?\b|\d+-Punkte-|\bPraxistest\b|\bim Test$|(?-i:\b[A-Z][\w-]* [A-Z\d][\w+-]*(?: [\w+-]+){0,3}) im Test:|\bausprobiert\b|(?:^|[:–-] )Ich (?:habe|hatte|teste|nutze|lasse|ließ)\b|\bwie .{3,60} hilft$|\bFührungsstärke\b|\bsinnvoll oder\b|\blohnt sich\b|\bzum Muss wird\b|\bSo (?:gelingt|klappt)\b|\bPrompts (?:für|zum|zur)\b|\bWelche[rs]? [\w-]+ (?:passt|eignet sich)\b|\bSo \w+ eine? [\w-]+ (?:sein|ihr)e?n?\b|(?:^|: )Vom [^:]{2,45} zu[mr]? "
     rf"|(?:^|[:–—-] )(?:Die |Diese |Das sind (?:die )?)?{_N} (?:[\w-]+ ){{0,2}}(?:Dinge|Gründe|Tools|Trends|Lehren|Prognosen|Thesen|Fragen|Schritte|Regeln|Fehler|Ideen|Wege|Strategien|Prompts|Beispiele|Fakten|Mythen|Learnings|Erkenntnisse|Alternativen|Cases)\b"
     rf"|(?:^|[:|–—-] )(?:(?!geben |gefährlich|tödlich|lebens|falsch|fragwürdig|schlecht|riskant|illegal|fatal)[\w-]+en? ){{0,3}}Tipps\b|\b{_N} (?:[\w-]+ ){{0,2}}Tipps\b|\bTipps (?:und|&) (?:Tricks|Tests|Kniffe|Empfehlungen)\b|\b(?:Prompt|Praxis|Profi|Experten|Spar|Kauf)-?Tipps\b"
     rf"|\b(?:die|diese) {_N} (?:wichtig|best|hilfreich|nützlich|spannend|häufig|beliebt|interessant|cool)sten\b|\bdiese (?:{_N} )?(?:Technologien|Trends|Tools|Apps|Gadgets|Prompts|Stellschrauben)\b"
     r"|\b(?:Prognosen|Vorhersagen|Trends)\b.{0,40}\bfür 20\d\d"
     r"|(?:^|[:–—-] )How to\b|^(?:The|An?|Your|Our) (?:[\w'’-]+ ){0,4}guide (?:to|for)\b|^(?:The )?(?:\d+ )?best\b|\b\d+ ways to\b|^\d{1,2} (?:[\w-]+ ){0,4}(?:ways|things|tips|reasons|startups|tools|prompts|lessons|takeaways|trends|charts|questions|books|predictions)\b|\bto watch\b|\bstartups? mapped\b"
     r"|\bneed to know\b|\bquestions,? answered\b|\bgame[- ]changer\b|^I (?:spent|tried|tested|asked|let|used|bought|wore|built|gave|created|made)\b|^I['’]m\b|^All the\b.{0,40}\bthat (?:can|will|work)\b|\b\d+ (?:[\w-]+ ){0,2}(?:leaders|experts|founders|CEOs|executives|startups|companies) (?:on|we|you|to)\b|\bhands[- ]on\b|(?<!peer )(?<!code )\breview:|\bpredictions? for 20\d\d"
     r"|^Comment (?:bien |se |s['’])?\w+(?:er|ir|re) |\bastuces\b|mode d['’]emploi|^Cómo \w+(?:ar|er|ir)(?:se)? |\btrucos\b|\bconsejos (?:para|de)\b"),
    ("汇总，不是一条新闻",
     r"\baus (?:Z|F|S|SZ|SPIEGEL|WELT|heise|t3n)\s?\+|^\(HBm\+\)|\bBlick ins Heft\b|\b(?:c['’]t|iX|Make|Mac & i) \d{1,2}/(?:20)?\d\d\b|^[\w-]*Ticker\s*:|^Neue [^:]{3,60} im (?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b|^\+\+\+|\| ?(?:c['’]t|Mac & i|iX|Make|heise)\b[^|]*$|^[\w-]+\.tv:|^TechCrunch Mobility:|^The Download:|\bRecap$|\bDie Lage am (?:Morgen|Abend)\b|\b(?:KI|AI)-(?:Briefing|Newsletter)\b|^c['’]t 3003\b|^(?:Kolumne|Glosse|Post zum Freitag)\b|^All the latest\b|\blatest news on\b|Podcasts?\s*:|podcast [»«„“”\"‚‘'›‹][^:]{2,60}:|[|:–-] ?[^|:]{0,30}Podcast$|\bPodcasts des Jahres|\bFolge \d+|Newsletter|\bQuiz:|^Quiz\b|(?:Kreuzwort|Bilder|Zahlen)rätsel|\bRätsel(?:ecke|spaß|:| der Woche)|Horoskop|Gewinnspiel|Verlosung|giveaway|(?:Live|News)-?blog|Live-?ticker|^EN DIRECT|\bder Woche\b|Tages(?:über|rück)blick"
     r"|(?:am liebsten|meist) ?(?:gelesen|geklickt)|\bmost[- ]read\b|(?:biggest|top) stories|(?:weekly|monthly|daily) (?:recap|roundup|round-up|digest)|(?:week|year) in review|Jahresrückblick|rétrospective"
     r"|Kurz informiert|Developer-Häppchen|Linktipps|Morning Briefing|Best of 20\d\d|\bKI-Update\b|#heiseshow|news we announced in|^\d+ Dinge, die|, and listen to\b"
     r"|^(?:Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag|Wochenende):"),
)]
# 媒体上的软文：英文的正经标题几乎不用动名词起头，这么起头的十有八九是企业出钱写的；德语的是「某某 GmbH：……」「公司：标题 / 副标题」这种通稿
PITCH = re.compile(r"^[^:]{2,70}\b(?:GmbH|AG|SE|KG|mbH)\b[^:]{0,20}:|^[^:/]{2,40}: .{20,} / [A-ZÄÖÜ]|^\d+ ?(?:%|Prozent) (?:weniger|mehr) [^:]{3,40}: (?:Wie|So)\b|^(?:Architecting|Modernizing|Powering|Scaling|Unlocking|Reimagining|Rethinking|Navigating|Accelerating|Driving|Transforming|Bridging|Closing|Harnessing|Redefining"
                   r"|Operationalizing|Building|Making|Securing|Preparing|Enabling|Future-proofing|Delivering|Realizing|Elevating|Empowering|Putting|Turning)\b")
# 公司自己的博客里替自己打广告的：几个小窍门、快来试试、你的公司该怎么用
CASE = re.compile(
    r"^How (?!we |our )|^(?:New|Better|More|\w+ new) ways to\b|\bcustomer stor(?:y|ies)\b|\bcase stud(?:y|ies)\b|^(?:Try|Get|Evolve|Explore|Discover|Meet the|Level up|Make the most|AI for|Helping|Supporting|Empowering)\b|\b(?:tips|prompts) of 20\d\d"
    r"|^\d+ (?:[\w-]+ ){0,4}(?:ways|things|tips|prompts)\b|\byour (?:business|organi[sz]ation|team|marketing)\b|\bbrings? practical\b")
# 替客户打广告的：开头是别家公司的名字，后面跟着「用了、省了、快了」；或者整句以「with 某某产品」收尾
GUEST = re.compile(
    r"^(?:The )?[A-Z][\w.&’'-]*(?: (?:AI|[A-Z][\w.&-]*)){0,2} (?:trusts|helps|helped|builds|built|widens|turns|turned|gets|ships|shipped|reviews|reviewed|cuts?|uses|used|scales|saves|saved|doubles"
    r"|improves|accelerates|transforms|deploys|powers|rethinks|reduces|speeds|automates|boosts|runs|makes|brings|frees|grows|completes|modernizes|streamlines)\b|\bwith [A-Z][\w‑.-]*(?: [A-Z\d][\w‑.-]*){0,2}$")
_NOT_GUEST = re.compile(r"^(?:Introducing|Announcing|Our|The (?![A-Z])|This|An?|New)\b")
PARTS = [(why, re.compile(rf"^(?:{rule})$", re.I)) for why, rule in (       # 网址里的一整段是这些的
    ("广告", r"anzeigen?|ads?|sponsored(?:-content)?|advertorials?|partner-?(?:content|inhalte?|zone)|paid-?(?:content|post)|brand-?(?:content|story|stories|world|voice|studio)"
             r"|native|promotions?|publireportage|customer-stories|whitepapers?"),
    ("优惠", r"gutscheine?|rabatte?|coupons?|deals?|schnaeppchen|angebote?|shop|shopping|bestenlisten?|kaufberatung|preisvergleich"),
    ("博彩", r"casinos?|sportwetten|gluecksspiel"),
    ("招聘", r"karriere|karrierewelt|stellenmarkt|jobs?"),
    ("荐股", r"anlagestrategie|musterdepots?"),
    ("攻略或测评", r"ratgeber|tests?|tipps?|how-?to|reviews?|anleitung(?:en)?"),
    ("活动或课程", r"academy|(?:[\w-]+-)?akademie|webinare?|events?|veranstaltungen|tickets?"),
    ("汇总，不是一条新闻", r"podcasts?|newsletters?|horoskope?|quiz|raetsel"),
    ("评论，不是新闻", r"meinung|idees|opinion(?:es)?|kolumnen?|columns?|columnists?"),      # heise、Handelsblatt、Le Monde、EL PAÍS 的评论栏，The Register、The Verge 的专栏
)]
# 德语里称呼读者「你」的，多半是攻略；说某个产品「现在能干什么了」的除外
_DU = re.compile(r"\b(?:du|dich|dir|dein(?:e[mnrs]?)?|euch|eu(?:er|re[mnrs]?))\b", re.I)
_SINCE = re.compile(r"\b(?:jetzt|ab sofort|künftig)\b", re.I)
_DO = re.compile(r"\b(?:so|wie|kannst|solltest|musst|hast) (?:\w+ )?(?:du|ihr|dir|euch)\b|\b(?:solltest|solltet|müsst|musst|hilft|helfen|lohnt)\b", re.I)
# 官方博客的标题里要有一样具体的东西：数字、产品名、人名地名，或者下面这些新闻字眼。一样都没有的是口号
_FACT = re.compile(r"\d|\b(?:introduc|announc|launch|releas|unveil|updat|polic|safety|standards?\b|framework|evaluations?\b|benchmark|misalign|alignment|oversight|security|federal|bill\b|laws?\b|open[- ]source|research|stud(?:y|ies)\b|acqui"
                   r"|partnership|joins\b|steps down|offices?\b|advisory|boards?\b|disrupt|misuse|threat|attack|incident|breach"
                   r"|cyber|biodefen[cs]e|bio-?(?:security|resilien)|vulnerabilit|exploit|jailbreak|guardrail|constraint|decepti|scheming|sabotage|harmful|abuse|fraud|scams?\b|maths?\b|mathemat|theorem|conjecture|proofs?\b|Millennium Prize|appoint|Officer\b|CEO\b)", re.I)
# TNW 登的投稿、管理鸡汤：开头泛泛而谈，全句没有一个数字、一个名字（AI 两个字不算名字）
_TALK = re.compile(r"^(?:Why|How|What|When|The|AI|At an?|Your?|Most|Every|Stop|Don['’]t|\w+ teams|Companies|Businesses|Enterprises|Leaders|Marketers|Founders)\b(?!.*(?:\d|[a-z,’'] (?!AI\b)[A-Z]))")
_BAD_SLUG = re.compile(r"^(?:anzeige|sponsored|partner-content|advertorial)-|-(?:sponsored|anzeige|advertorial|brnd|brandvoice)(?:-\d+)?(?:\.html?)?$", re.I)
_BAD_HOST = re.compile(r"^(?:shop|store|jobs?|karriere|karrierewelt|stellenmarkt|academy|akademie|anzeigen|gutscheine?|angebote?|events?|partner|sponsored|deals|preisvergleich)\.", re.I)
_BROKEN = re.compile("\ufffd|[ÃÂ][\u0080-\u00bf]|â€")            # 编码认错了留下的乱码
_LOCAL = re.compile(r"/(?:Users/[A-Za-z0-9_-]|Volumes/|home/[a-z])")       # 和 pages-deploy.yml 的产物闸同一条：撞上了会挡住整个网站


def about(src, title, filed=False):
    """标题说的是不是 AI。读者只看得到标题，所以只看标题，不看导语。filed：这家自己把它归在 AI 栏。"""
    if src.kind == "官":
        return True
    title = _SAYS.sub(" ", title)
    if src.lang in ("fr", "es"):                            # 法语、西语里，产品名也可能是人名：后面跟着姓的不算
        title = re.sub(rf"(?:{radar.GENERAL_AI_WORDS.pattern})(?=\s[A-ZÀ-Ý][a-zà-ÿ]{{2,}})",
                       lambda m: m.group(0) if m.group(0).isupper() else " ", title)
    return bool(radar.about_ai(WEAK.sub(" ", title)) or named(title) or (filed or src.kind == "专") and (_IN_AI.search(radar.NOT_AI.sub(" ", title)) or _DEAL.search(title)))


def slogan(title):
    """官方博客里的口号：去掉公司自己的名字和 AI 两个字，再没有一样具体的东西。"""
    t = " ".join(re.sub(r"\b(?:OpenAI|Google(?: DeepMind)?|Microsoft|Apple|AI)(?:['’]s)?\b", " ", title).split())
    if _FACT.search(t) or radar.GENERAL_AI_WORDS.search(t) or re.search(r"\b[A-Z][a-z]+[A-Z]|^[A-Z]\w+:", t):      # 词中间有大写字母的，是名字
        return False
    long = re.findall(r"[^\W\d_]{4,}", t)
    if sum(w[0].isupper() for w in long) > 0.6 * len(long):      # 每个词都大写的标题，看不出哪个是名字
        return True
    return not re.search(r"(?<=[a-z,] )(?:[A-Z]\w+|[A-Z]{2,})", t)


def guest(src, title):
    """是不是替客户打广告的。说自家的不算；开头是产品名、后面再没提别的 AI，也当是说自家。"""
    ai = radar.GENERAL_AI_WORDS.match(title)
    own = title.startswith(src.name) or ai and not radar.GENERAL_AI_WORDS.search(title, ai.end()) or _NOT_GUEST.match(title)
    return src.guests and not own and bool(GUEST.search(title))


def why_not(src, title, url, pub, now, lead="", paid=False, filed=False):
    """这条为什么不能放；能放就是空的。"""
    if not pub:
        return "时间不明"
    if pub > now:
        return "时间比现在晚"
    if now - pub > timedelta(hours=WINDOW_H):
        return f"超过 {WINDOW_H} 小时"
    p = urllib.parse.urlsplit(clean_url(url))
    host, parts = p.hostname or "", [x for x in p.path.split("/") if x]
    if not parts or not any(host == h or host.endswith("." + h) for h in src.hosts):
        return "网址不对"
    told = re.search(r"anzeigen?\b", title, re.I)           # 德语的 Anzeige 也是「报案」：标题里真有这个词的，网址里那个是照标题拼的
    if paid or AD.search(title) or AD.search(lead) or _BAD_HOST.search(host) or any(_BAD_SLUG.search(x) and not (told and "anzeige" in x.lower()) for x in parts):
        return "广告"
    for why, rule in PARTS:
        if any(map(rule.match, parts)):
            return why
    if src.skip and re.search(src.skip, p.path):
        return "这家不要的栏目"
    if src.feed == "heise" and "/hintergrund/" in p.path and not (EUROPE.search(title) or named(title)):      # 这一栏多半是写给程序员的专业长文
        return "专业长文，不是新闻"
    if _BROKEN.search(title):
        return "标题的字坏了"
    if not TITLE[0] <= len(title) <= TITLE[1] or len(re.findall(r"[^\W\d_]{2,}", title)) < 2:
        return "标题太短或太长"
    if not about(src, title, filed):
        return "没说 AI"
    for why, rule in RULES:
        if rule.search(title):
            return why
    if src.lang == "de" and _DU.search(title) and (_DO.search(title) or not _SINCE.search(title)):
        return "攻略或清单，不是新闻"
    if "Mein Forum" in lead:                                # DER STANDARD 的读者来稿
        return "读者来稿，不是新闻"
    if (CASE if src.kind in "官企" else PITCH).search(title) or guest(src, title) or src.kind in "官企" and slogan(title) or src.feed == "TNW" and _TALK.search(title):
        return "软文"
    if not fit(title) or not fit(url):
        return "不能往外写的字样"
    return ""


def fit(text):
    """网站的产物闸拦的字样，这里先拦：一条快讯不能挡住整个网站。"""
    return not (brand_violation(text) or _LOCAL.search(text))


# ---------- 题材、语言、欧洲 ----------
TOPICS = {      # 键: (中, 德, 英, 标题里的字眼)。从上往下，先中先得；都不中是「其他」。只按标题归，难免有不准的
    "recht": ("法律与政策", "Recht & Politik", "Law & policy", re.compile(
        r"Gesetz|[Vv]erordnung|\bAI Act\b|\bIA Act\b|Urheberrecht|[Cc]opyright|droits? d['’]auteur|\bKlage|[Vv]erklag|geklagt|[Gg]ericht\b|\bUrteil|Richter|\b[Jj]udges?\b|\bjuges?\b|EuGH|\bBGH\b|DSGVO|GDPR|\bCNIL\b|Datenschutz"
        r"|[Rr]egulier|[Rr]egulat|[Rr]égul|Behörde|Bundes(?:tag|rat|regierung|kartellamt|netzagentur)|Minister|\bKommission\b|\bCommission\b|Parlament|Parliament|\bEU\b|\bUE\b|\bONU\b|\bUNO?\b|Congress|Kongress|\bSenat|White House"
        r"|\b[Ff]ederal\b|[Gg]overnment|[Gg]overnor|Gouverneur|[Gg]ouvernement|\blawsuit|\b[Ss]u(?:es?|ed|ing)\b|\b[Cc]ourt\b|\b[Ll]aws?\b|\bbill\b|\b[Bb]an(?:s|ned|ning)?\b|[Aa]ntitrust|verbiet|[Vv]erbot|\bloi\b|règlement|\bjustice\b"
        r"|\bprocès\b|tribunal|Trump|[Ee]xport(?:kontroll|verbot| control)|Sanktion|\b[Pp]olicy\b|\bley\b|demanda|Wahl(?:en|kampf|recht)?\b|\b[Ee]lections?\b")),
    "sicherheit": ("安全", "Sicherheit", "Safety & security", re.compile(
        r"sicherheit|security|\bsafety\b|sécurité|seguridad|cyber|ciber|\bhack|gehackt|piratage|sicherheitslücke|\blücken?\b|schwachstelle|vulnerab|exploit|malware|\bangriff|\battack|betrug|\bfraud|\bscams?\b|deepfake|datenleck|\bbreach"
        r"|\brogue\b|misalign|alignment|oversight|überprüfung|kill switch|jailbreak|surveillance|überwachung|kontrollverlust|dérapage|\brisk|risiko|risiken|\brisques?\b|täusch|darknet|kriminal|kriminell|\bcriminals?\b|\bpolizei|\bpolice\b", re.I)),
    "robotik": ("机器人", "Robotik", "Robotics", re.compile(r"robot|humanoid|drohne|\bdrones?\b|autonom\w* (?:fahr|driv)|selbstfahr|self-driving|driverless", re.I)),
    "infrastruktur": ("芯片与算力", "Chips & Rechenzentren", "Chips & data centers", re.compile(
        r"chip|halbleiter|semiconductor|\bpuces?\b|\bGPUs?\b|nvidia|rechenzentr|data ?cent(?:er|re)|centros? de datos|supercomputer|\bASML\b|\bTSMC\b|strom(?:verbrauch|hunger|netz)|power grid", re.I)),
    "forschung": ("研究", "Forschung", "Research", re.compile(
        r"studie\b|\bstudien\b|forsch|research|scientist|mathemati|physi[ck]|\bstud(?:y|ies)\b|\bpapers?\b|benchmark|étude|chercheu|estudio|investigador|universit|\bDNA\b|\bDNS\b|genom|enzym|protein|biolog|\bcells?\b", re.I)),
    "marketing": ("营销与零售", "Marketing & Handel", "Marketing & retail", re.compile(
        r"(?<!be)(?<!er)werb(?:ung|e|egeschäft|etreibende)\b|marketing|\bSEO\b|\bads?\b|advertis|kampagne|publicité|e-?commerce|online-?handel|\bhandel\b|händler|retail|shopping|suchmaschine|google-suche|ki-suche|ai search|ai (?:mode|overviews?)\b", re.I)),
    "unternehmen": ("公司与资本", "Unternehmen & Geld", "Business & money", re.compile(
        r"milliard|\bbillion|\bmillion|\bmio\b|\d\s?(?:bn|m)\b|börse|\bIPO\b|finanzier|funding|\braises?\b|levée|valuation|bewertung|übern(?:imm|ahm|ehm)|acqui|\bbuys?\b|invest|startups?\b|start-ups?\b|umsatz|gewinn\b|revenue"
        r"|stellenabbau|entlass|layoffs?|\bCEO\b|gründer|founder|partnerschaft|partnership|entreprise|empresa|unternehmen\b|companies\b|konzern", re.I)),
    "modelle": ("模型与产品", "Modelle & Produkte", "Models & products", re.compile(
        r"modell|\bmodels?\b|modèle|modelo|\bLLMs?\b|chatbot|assistent|assistant|\bagent|\bapps?\b|launch|introduc|releas|veröffentlich|stellt .* vor|startet|neue[rsn]? (?:version|funktion)|funktionen|open[- ]source|\btools?\b"
        r"|browser|\bvoice\b|sprachmodus|plugin|\bnow\b|\bjetzt\b|ist da\b|\bcan\b|\bkann\b|token|features?\b", re.I)),
    "gesellschaft": ("工作与生活", "Arbeit & Alltag", "Work & life", re.compile(
        r"alltag|(?<!mit)arbeit|\bjobs?\b|beruf|schule|bildung|student|studier|kinder|eltern|mensch|gesellschaft|kultur|musik|\bfilm|kunst\b|\bbuch|\blivre|spiel|hollywood|sprache|\bworkers?\b|\bworkforce|people|humans?\b|\bkids\b|teacher|school"
        r"|culture|\bart(?:ists?)?\b|movie|\bbooks?\b|emploi|travail|société|entwickler|developers?\b", re.I)),
}
OTHER = ("其他", "Weitere", "Other")

# 标题讲的是不是欧洲的事：欧盟机构和法规、欧洲国家和大城市、当家的政治人物、欧洲公司，德、法、西、英四种写法。
# 媒体在欧洲、讲的是美国的事，不算（US-Bundesgericht、Bundesstaaten 是美国的）。英国不算。
EUROPE = re.compile(
    r"\bE\.?U\b\.?(?!R)|\bUE\b|\b(?:[Ww]est|[Oo]st|[Mm]ittel|[Nn]ord|[Ss]üd)?[Ee]urop(?!a Clipper)|\bEZB\b|\bBCE\b|\bECB\b|EuGH|DSGVO|\bRGPD\b|\bGDPR\b|\b(?:AI|IA|KI)[- ](?:Act|Verordnung|Gesetz)\b|\bDigital(?:er|en|e)?[ -]Omnibus|\bHochrisiko|\bDigital (?:Services|Markets) Act\b"
    r"|[Vv]on der Leyen|\bVirkkunen\b|\bBrüssel|\bBrussels\b|\bBruxelles\b|\bBruselas\b"
    r"|\b[Dd]eutsch|\bGerman(?:y|s)?\b|\b[Aa]llemagne\b|\b[Aa]llemand|\bAlemania\b|\balem[aá]n|(?<!US-)\bBundes(?!staat|gericht|richter|behörde)|\bLandtag|\bBGH\b|\bBSI\b|\bBKA\b|\bLKA\b|\bBND\b|Verfassungsschutz|\b[Mm]ittelst[aä]nd|\bhierzulande\b"
    r"|\bMerz\b|\bWildberger|\bDobrindt|\bPistorius|\bMacron|\bMeloni\b"
    r"|\bBerlin|\bHamburg|\bMünch(?:en|ner)|\bMunich\b|\bBayern|\b[Bb]ayerisch|\bKöln|\bCologne\b|\bFrankfurt|\bStuttgart|\bDüsseldorf|\bLeipzig|\bDresden|\bNürnberg|\bHeidelberg|\bAachen|\bKarlsruhe|\bDarmstadt|\bSachsen|\bHessen|\bBrandenburg|\bLausitz|Nordrhein"
    r"|\b[Öö]sterreich|\bAustrian?s?\b|\bWien(?:er)?\b|\bVienna\b|\bGraz\b|\bLinz\b|\b[Ss]chweiz|\bSwiss\b|\bSwitzerland\b|\bSuisse|\bZürich|\bZurich\b|\bGenf\b|\bGeneva\b|\bLausanne\b"
    r"|\bFrankreich|\b[Ff]ranzösisch|\bFrance\b|\b[Ff]rançais|\bFrancia\b|\bFrench\b|\bParis(?:er)?\b(?! Hilton)|\bGrenoble|\bLyon\b|\bNiederl(?:ande|änd)|\bniederländ|\bNederland|\bNetherlands\b|\bDutch\b|\bPays-Bas\b|\bAmsterdam|\bRotterdam|\bEindhoven"
    r"|\bSpani(?:en|sch)|\bspanisch|\bEspaña|\bespañol|\bSpain\b|\bSpanish\b|\bMadrid\b|\bBarcelona\b|\bItal(?:y|ian|ien|ia|ie)|\bitalien|\bPortug|\bportugi|\bLissabon\b|\bLisbon\b|\bGriech|\bgriech|\bGree(?:ce|k)\b|\bBelgi|\bbelgisch|\bLuxemb"
    r"|\bPol(?:en|and|ish)\b|\bpolnisch|\bWarsaw\b|\bWarschau|\bTschech|\btschech|\bCzech|\bPrag(?:ue)?\b|\bUngarn|\bungarisch|\bHungar|\bRumän|\brumän|\bRomania|\bBulgar|\bEst(?:land|onia)|\bLitauen|\bLithuania|\bLettland|\bLatvia"
    r"|\bSchwed|\bschwed|\bSwed(?:en|ish)\b|\bStockholm|\bNorweg|\bnorweg|\bNorway|\bOslo\b|\bDän(?:emark|isch)|\bdänisch|\bDenmark\b|\bDanish\b|\bKopenhagen|\bCopenhagen|\bFinn(?:land|isch|ish)|\bFinland|\bfinnisch|\bHelsinki|\bIrland|\birisch|\bIreland\b|\bIrish\b|\bDublin\b"
    r"|\bMistral\b|\bAleph Alpha\b|\bDeepL\b|\bBlack Forest Labs\b|\bHelsing\b|\bParloa\b|\bElevenLabs\b|\bLovable\b|\bn8n\b|\bNeura Robotics\b|\bNebius\b|\bKlarna\b|\bSpotify\b|\bZalando\b|\bOtto\b|\bSchwarz[- ](?:Gruppe|Group|Digits)\b|\bLidl\b|\bKaufland\b"
    r"|\bSiemens\b|\bSAP\b|\bASML|\bInfineon|\bBosch\b|\b(?:Deutsche )?Telekom\b|\bAirbus\b|\bVolkswagen|\bVW\b|\bBMW\b|\bMercedes|\bAudi\b|\bPorsche\b|\bCariad\b|\bBASF\b|\bRheinmetall|\bRenault\b|\bStellantis\b|\bVolvo\b|\bNokia\b|\bEricsson\b|\bNovo Nordisk\b|\bAllianz\b|\bLufthansa\b"
    r"|\bBitkom\b|\bIfo\b|Fraunhofer|Max-Planck|\bDFKI\b|\bETH\b|\bEPFL\b|\bCERN\b")


def topic_of(title):
    return next((k for k, row in TOPICS.items() if row[3].search(title)), "sonstiges")


def lang_of(src, url):
    """标题是什么语言：网址第一段写着 /de/、/en/ 的按它，别的按这家来源平常用的。"""
    first = urllib.parse.urlsplit(url).path.split("/")[1:2]
    return first[0].lower() if first and first[0].lower() in ("de", "en", "fr", "es", "it", "nl") else src.lang


# ---------- 同一件事 ----------
# 怎么认见 同一件事.py。这里管两样：同一家网站把一篇换个网址再发一次的，不收；导语里的词打散存着，帮着认
_TAIL = re.compile(r"\s*(?:\bweiterlesen\b|\bDieser (?:Artikel|Beitrag) (?:ist|erschien)|\bDer Beitrag .{3,200} erschien zuerst|\bThe post .{3,200} appeared first|\bL['’]article .{3,200} est apparu|\bContinue reading|\bRead (?:more|the full)|\[…\]).*$", re.I | re.S)
HOUSE = {"Google DeepMind": "Google"}        # 名字不同、其实是一家的：两边的博客常发同一篇，「几家在报」只算一家


def stems(src, title, url, lead):
    """导语里有、标题里没有的词，各留头几个字母、打散排好。只用来认「同一件事」，拼不回原文，也不往外写。"""
    lang = lang_of(src, url)
    return " ".join(sorted(same.bag(_TAIL.sub("", lead)[:400], lang) - same.bag(title, lang)))


def twin(a, b):
    """同一家的两条其实是一篇：标题一样，或者只差一两个字，差的又不是名字和数字。"""
    ka, kb = radar.story_key(a["title"], a["url"]), radar.story_key(b["title"], b["url"])
    if ka and ka == kb:
        return True
    ga, gb = (same.bag(x["title"], BY_FEED[x["feed"]].lang) for x in (a, b))
    return versions_of(a["title"]) == versions_of(b["title"]) and len(ga & gb) >= 0.8 * max(1, len(ga | gb)) and not same.renamed(a["title"], b["title"])


_UUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
_SERIAL = re.compile(r"(?<![^/_.-])\d{6,}(?![^/_.])")
_DAY = re.compile(r"(?:20\d\d|2[4-9])(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])")
_LAST = re.compile(r"(?<![^/_.-])\d{6,}(?=(?:\.html?)?/?$)")
_ENDS = frozenset({"heise.de", "t3n.de", "golem.de", "faz.net", "handelsblatt.com", "horizont.net", "theregister.com"})      # 这几家的网址总以编号收尾：数过六千多个真网址，没有例外


def number(url):
    """网址里那串文章编号，写成「哪家|编号」：来源改了标题，网址常跟着变，这串不变（t3n、heise、Golem、F.A.Z. 都这样）。没有的返回空的。
    只认六位以上、前后都有分隔的。日期不认；整千的数多半是标题里的字，也不认，除非它自己占一整段。总以编号收尾的那几家，末尾那个就是，别的数都不看。"""
    path, site = urllib.parse.urlsplit(url).path, radar.site_of(url)
    last = site in _ENDS and _LAST.findall(path)
    found = last or _UUID.findall(path) or [n for n in _SERIAL.findall(path) if not _DAY.fullmatch(n) and (not n.endswith("000") or f"/{n}/" in f"{path}/")]
    return "|".join([site, *found]) if found else ""


def marks(**what):
    return [hashlib.sha256(f"{kind}|{x}".encode()).hexdigest()[:16] for kind, x in what.items() if x]


def prints(url, title=""):
    """一条消息的几个指纹，都是哈希：网址；哪家＋文章编号；标题（只看字母和数字）。撤下名单里记的就是它们，对上一个就算。"""
    return [url_id(url), *marks(编号=number(url), 标题=radar.story_key(title, url))]


def traces(url, title):
    """认「这篇以前见过」用的两个指纹：哪家＋编号，网址里没有编号的就用网址；哪家＋标题。来源给旧文章改日期的时候，标题、网址也可能跟着改，两样里多半还剩一样。
    标题只在同一家里比：两家各写各的，标题也会一模一样。"""
    key = radar.story_key(title, url)
    return [prints(url)[-1], *marks(本家标题=key and f"{radar.site_of(url)}|{key}")]


# ---------- 数据分支里存的东西 ----------
# items  放过的条目：id、title、url、feed（雷达里的名字）、pub（发布时间）、at（哪一轮收的）、filed（这家自己归在 AI 栏）、w（导语里的词，见 stems）
# state  ok 上次成功的时间；fails 连着没成的几次；sites 每家网站上次什么时候问的、歇到几点；feeds 每路的 ETag；rules 规则的指纹；
#        seen 见过的文章头一次写的发布时间，和最近是哪天还看见它，见 update；blocked 先前跳过的（刷屏时挡下的、头一次收时没要的），记 14 天；
#        deploy 上次叫部署是什么时候、数据新到几点、网上该有哪几条
# book   人撤下过的，{指纹: 哪一天}，见 prints。不过期，停了、清空了也留着
# mended 坏了、从历史里换回来的是哪几个文件，只有人下命令的时候才修，见 load
Store = collections.namedtuple("Store", "tip on note items state book mended", defaults=({}, ()))
EMPTY = Store("", False, "", [], {})
Reply = collections.namedtuple("Reply", "src url rows page error")       # rows：读出来的条目；None＝对方说没变，或者没成


def rules_id():
    """规则和来源的指纹。改过规则以后的第一轮不带 ETag，把每家的订阅源整份重读一遍，免得漏掉旧规则挡掉的。"""
    mine = b""
    for path in (os.path.abspath(__file__), os.path.abspath(same.__file__), same.TABLE):
        with open(path, "rb") as f:
            mine += f.read()
    return hashlib.sha1(mine + radar.GENERAL_AI_WORDS.pattern.encode() + repr(sorted(FEED_URL.items())).encode()).hexdigest()[:12]


def due(state, now):
    """这一轮该问谁：([(Source, 网址)], [还没满一小时的几家各差几秒], {在歇着的网站: 为什么})。一家网站只问一路，两路的轮着来。"""
    turn, wait, rest = {}, {}, {}
    for src, url in lanes():
        site = radar.site_of(url)
        rec = state.get("sites", {}).get(site, {})
        until, asked = when(rec.get("until")), when(rec.get("asked"))
        left = SITE_EVERY - (now - asked).total_seconds() if asked and asked <= now else 0
        if until and until > now:
            rest[site] = f"{src.name}（{rec.get('why', '')}，歇到 {rec['until'][5:16].replace('T', ' ')}）"
        elif left > 0:
            wait[site] = left
        else:
            last = state.get("feeds", {}).get(url, {}).get("asked", "")
            if site not in turn or last < turn[site][0]:
                turn[site] = (last, src, url)
    return [(src, url) for _, src, url in turn.values()], list(wait.values()), rest


# 报上网址，对方有事找得到人；要压缩过的，十家一轮从六百多 KB 降到一百多
WHO = {"User-Agent": f"Mozilla/5.0 (compatible; FeedReader/1.0; +{SITE}/about.html)", "Accept-Encoding": "gzip"}


@contextlib.contextmanager
def at_most(seconds):
    """里头的事最多做这么久，到点就打断。"""
    def ring(*_):
        raise TimeoutError(f"读了 {seconds} 秒还没读完")
    was = signal.signal(signal.SIGALRM, ring)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, was)


def ask(turn, state):
    """把该问的问一遍，返回 [Reply]。带上次的 ETag，几天没整份读过的不带；一家一次，失败不重试；让转到别家网站去的不跟。"""
    radar.TRIES = 1
    known = state.get("feeds", {}) if state.get("rules") == rules_id() else {}
    heads = {}
    for _, url in turn:
        rec = known.get(url, {})
        read, asked = when(rec.get("read")), when(rec.get("asked"))
        if not read or not asked or asked - read > timedelta(days=REREAD_DAYS):
            rec = {}
        heads[url] = {**WHO, **{k: v for k, v in (("If-None-Match", rec.get("etag")), ("If-Modified-Since", rec.get("modified"))) if v}}
    own = {url: (*src.hosts, radar.site_of(url)) for src, url in turn}
    out = []
    for (src, url), page in zip(turn, radar.fetch_all([u for _, u in turn], FETCH_LIMIT, TIMEOUT, heads, own)):
        rows, error = None, None
        if isinstance(page, Exception):
            error, page = page, None
        elif page.status != 304:
            try:
                with at_most(PARSE_LIMIT):
                    rows = read_feed(src.feed, page.text)
            except Exception as e:                          # 一家的内容怪，只丢这一家
                error, page = e, None
        out.append(Reply(src, url, rows, page, error))
    return out


def rest_until(error, n, now):
    """这家没答上来，歇到什么时候。n：连着第几次。
    明说不给（401、403、404、410、429、451，或 503 带 Retry-After）：歇 2、4、8、16、24 小时，对方说了更久就按对方的。
    连不上、超时、内容不对：头两次照常下一轮再问，第三次起歇 2、4、8 小时，最多 12 小时。"""
    code, said, heads = getattr(error, "code", None), 0.0, getattr(error, "headers", None)
    raw = (heads.get("Retry-After") or "").strip() if heads else ""
    if raw.isdigit():
        said = int(raw) / 3600
    elif raw:
        with contextlib.suppress(TypeError, ValueError):
            said = (email.utils.parsedate_to_datetime(raw) - now).total_seconds() / 3600
    if code in (401, 403, 404, 410, 429, 451) or code == 503 and raw:
        hours = max(min(24, 2 ** min(n, 5)), min(said, 24 * 7))
    else:
        hours = min(12, 2 ** min(n - 2, 4)) if n >= 3 else 0
    return iso(now + timedelta(hours=hours)) if hours else ""


def blame(error):
    """一句话说清一家为什么没成。"""
    code = getattr(error, "code", None)
    return f"HTTP {code}" + ("，要转到别处去，没跟" if 300 <= code < 400 else "") if code else str(getattr(error, "reason", "") or error or type(error).__name__)[:60]


class Round:
    """一轮的结果，写运行页用。flood：刷屏的几家；first：头一次收、只要了最新几条的几家；trouble：这一轮不算数的原因；halt：得停下来的原因。"""
    def __init__(self):
        self.new, self.dropped, self.bad, self.flood, self.first, self.asked, self.good, self.trouble, self.halt = [], collections.Counter(), [], [], [], 0, 0, "", ""


def banned(store, id_, url, title=""):
    """不许上网的：人撤下过的，或者先前跳过的（刷屏时挡下的、头一次收时没要的）。是就说出为什么，不是就是空的。"""
    mine, blocked = (id_, *prints(url, title)), store.state.get("blocked", {})
    return "撤下过的" if any(k in store.book for k in mine) else "先前跳过的" if any(k in blocked for k in mine) else ""


def update(store, replies, now, resting=0):
    """把一轮抓到的并进去，返回 (新的 Store, Round)。只算，不碰网络、不碰 git：别的任务抢先推了，就在它的结果上重算一遍。
    resting：在歇着、这一轮没问的有几家，算「答得上来的占几成」时也算进分母。
    来源会把旧文章整批改成新日期。所以见过的文章，连太旧没收的在内，都记着头一次写的发布时间，以后一律按那个算；
    还列在来源里的一直记着，SEEN_DAYS 天没再看见才忘。"""
    state, r = json.loads(json.dumps(store.state)), Round()
    sites, feeds = state.setdefault("sites", {}), state.setdefault("feeds", {})
    seen, blocked = state.setdefault("seen", {}), state.setdefault("blocked", {})      # seen 的值写成「头一次的发布时间 最近看见的那天」
    items = {i["id"]: dict(i) for i in store.items}
    numbered = {number(i["url"]): k for k, i in items.items()}
    r.asked, r.good = len(replies), sum(1 for x in replies if not x.error)
    r.bad = [f"{x.src.name}（{blame(x.error)}）" for x in replies if x.error]
    for x in replies:                                       # 谁答了、谁没答，不管这一轮算不算数都记下
        site = radar.site_of(x.url)
        n = sites.get(site, {}).get("n", 0) + 1 if x.error else 0
        until = rest_until(x.error, n, now) if x.error else ""
        sites[site] = {"asked": iso(now), **({"n": n, "why": blame(x.error)} if n else {}), **({"until": until} if until else {})}
        feeds[x.url] = {**feeds.get(x.url, {}), "asked": iso(now)}
    if r.good < (r.asked + resting) * GOOD_SHARE or not r.good:
        r.trouble = f"问了 {r.asked} 家，{r.good} 家答上来，另有 {resting} 家在歇着，这一轮不算数"
        return store._replace(state=state), r

    fresh, told_us, met, novel, done = {}, {}, [], set(), set()
    for x in replies:
        if x.error:
            continue
        read, early = when(feeds[x.url].get("read")), False
        if not read or now - read > timedelta(days=KEEP_DAYS):
            novel.add(x.src.feed)
        for row in x.rows or ():
            title, url, pub = row["title"], row["url"], row["pub"]
            if not (title and url):
                r.dropped["网址不对"] += 1
                continue
            id_, no = url_id(url), number(url)
            if id_ not in items and no:
                id_ = numbered.setdefault(no, id_)          # 标题改了、网址跟着变的，还是那一条
            if id_ in done:                                 # 一份订阅源里列了两遍的，听头一遍的，不然标题会来回变
                r.dropped["同一家重复"] += 1
                continue
            mine = traces(url, title)
            first = min((t for t in (when(items.get(id_, {}).get("pub")), *(when(seen.get(k, "")[:20]) for k in mine)) if t), default=None)
            pub = min(pub, first) if pub and first else pub or first
            why = banned(store, id_, url, title) or why_not(x.src, title, url, pub, now, row["lead"], row["paid"], row["filed"])
            early |= why == "时间比现在晚"
            old = why == f"超过 {WINDOW_H} 小时"
            if first or old or not why:
                met.append((mine, iso(pub)))
            if why:
                if not old:
                    items.pop(id_, None)                    # 放过的标题改了，改完不合规矩：撤
                r.dropped[why] += 1
                continue
            done.add(id_)
            item = {"id": id_, "title": title, "url": url, "feed": x.src.feed, "pub": iso(pub), "at": iso(now), "filed": row["filed"], "w": stems(x.src, title, url, row["lead"])}
            if id_ in items:
                items[id_].update(title=title, url=url, pub=item["pub"], filed=item["filed"], w=item["w"])
            else:
                near = (i for i in (*items.values(), *fresh.values()) if radar.site_of(i["url"]) == radar.site_of(url))
                if any(twin(i, item) for i in near):
                    r.dropped["同一家重复"] += 1
                else:
                    fresh[id_] = item
        if x.page and x.page.status != 304:
            told_us[x.url] = {"read": iso(now), **({} if early else {"etag": x.page.etag, "modified": x.page.modified})}      # 有提前写了时间的，下一轮要整份重读

    for feed, n in collections.Counter(i["feed"] for i in fresh.values()).items():      # 先一家一家看：谁刷屏只丢谁的，别家照收
        name, rows = BY_FEED[feed].name, sorted((i for i in fresh.values() if i["feed"] == feed), key=lambda i: i["pub"], reverse=True)
        span = lambda k, m: when(rows[k]["pub"]) - when(rows[k + m - 1]["pub"])      # 从第 k 条起的 m 条，头尾差多久
        first = n > FLOOD and feed in novel and span(0, PER_SITE) > timedelta(hours=1)      # 头一次收，攒了三天的，多也平常；最新的十条挤在一小时里的不算，那多半是旧文章刚改了日期
        if n > FLOOD and not first:
            bad, rest = rows, []
        else:                                               # 条数没到刷屏的，挤在同一刻的那一堆也不要，别的照收
            jam = {k + j for k in range(n - JAM + 1) if span(k, JAM) <= timedelta(minutes=10) for j in range(JAM)}
            bad, rest = [i for k, i in enumerate(rows) if k in jam], [i for k, i in enumerate(rows) if k not in jam]
        late = rest[PER_SITE:] if first else []
        if bad:
            r.flood.append(f"{name} {n} 条" if bad is rows else f"{name} {len(bad)} 条挤在同一刻")
            r.dropped["一家刷屏"] += len(bad)
        if first:
            r.first.append(f"{name} {n} 条")
            r.dropped.update(["头一次收，没要的"] * len(late))
        for i in bad + late:
            blocked.update(dict.fromkeys((i["id"], *prints(fresh.pop(i["id"])["url"])), iso(now)))
    last = when(state.get("ok"))
    known = last and state.get("rules") == rules_id()       # 第一次跑、改过规则、人刚点了「开」：新条目本来就多
    hours = min(WINDOW_H, max(1.0, (now - last).total_seconds() / 3600)) if known else WINDOW_H
    limit = FLOOD_ALL[0] + FLOOD_ALL[1] * hours
    if len(fresh) > limit:
        most = collections.Counter(BY_FEED[i["feed"]].name for i in fresh.values()).most_common(5)
        r.halt = (f"一次多出 {len(fresh)} 条新的，按距上次成功 {hours:.0f} 小时算，最多该有 {limit:.0f} 条。这一批一条都没放，也没记进哪本名单："
                  f"看过没问题，再点「开」就会重新收。最多的几家：{'、'.join(f'{n} {c} 条' for n, c in most)}")
        return store._replace(state=state), r

    r.new = sorted(fresh.values(), key=lambda i: i["pub"], reverse=True)
    items.update(fresh)
    today, week = iso(now)[:10], iso(now - timedelta(days=REREAD_DAYS))[:10]
    for mine, pub in met:
        for k in mine:
            was, on = seen.get(k, "")[:20], seen.get(k, "")[21:]
            first = min(pub, was) if when(was) else pub
            if first != was or on < week:                   # 看见的日子一周改一次就够，天天改，数据分支白白长大
                seen[k] = f"{first} {today}"
    for url, said in told_us.items():
        feeds[url] = {"asked": feeds[url]["asked"], **{k: v for k, v in said.items() if v}}
    state.update(ok=iso(now), rules=rules_id())
    ago = lambda days: iso(now - timedelta(days=days))
    state["seen"] = {k: v for k, v in seen.items() if when(v[:20]) and (v[21:] or v[:10]) > ago(SEEN_DAYS)[:10]}
    state["blocked"] = {k: v for k, v in blocked.items() if when(v) and v > ago(KEEP_DAYS)}
    keep = [i for i in items.values() if i["pub"] > iso(now - timedelta(hours=WINDOW_H) - same.FAR)]      # 过了窗口的再留两天，见 listed
    return store._replace(items=sorted(keep, key=lambda i: (i["pub"], i["id"]), reverse=True), state=state), r


# ---------- 对外的样子 ----------
UPDATE = ("一天多次自动更新，只有标题和链接，按规则挑，没有人工过目，可能有误；没有新条目就不更新。请别超过 1 次/分钟。"
          " / DE: Mehrmals täglich automatisch aktualisiert, nur Überschriften und Links, nach festen Regeln und ohne redaktionelle Prüfung; ohne neue Einträge keine Aktualisierung. Bitte höchstens 1 Abruf pro Minute."
          " / EN: Updated automatically several times a day: headlines and links only, picked by fixed rules, not reviewed by a person; no update when there is nothing new. Please keep to at most 1 request per minute.")
LICENSE = (f"标题和文章归各来源所有；这里只列标题和原文链接。报错、要求撤下：{SITE}/about.html#live"
           f" / DE: Überschriften und Artikel gehören den jeweiligen Quellen. Fehler melden, Entfernung verlangen: {SITE}/about.html#live-de"
           f" / EN: Headlines and articles belong to their sources. Report an error or ask for removal: {SITE}/about.html#live-en")


def grouped(store, now):
    """存着的条目按现在的规则再过一遍（规则收紧了，旧的跟着下来），同一件事的归到一起。
    返回：[(条目, 来源, 发布时间, 语言, 标题)]；同一种语言的一组组；几种语言合起来的一组组。组里写的是前面那张单子的第几条，先放上网的在前。"""
    ok = []
    for i in store.items:
        src, pub = BY_FEED.get(i["feed"]), when(i["pub"])
        if src and pub and not banned(store, i["id"], i["url"], i["title"]) and not why_not(src, i["title"], i["url"], pub, min(now, pub), filed=i.get("filed", False)):
            lang = lang_of(src, i["url"])
            ok.append((i, src, pub, lang, same.Head(i["title"], lang, pub, i.get("w", "").split())))
    ok.sort(key=lambda x: (x[0]["at"], x[0]["pub"], x[0]["id"]))        # 先放上网的那家当代表，不随后来的变
    return ok, *same.bundle([x[-1] for x in ok])


def listed(store, now):
    """现在该在网上的条目，新的在前。同一件事、同一种语言只出一条，别家记在 also_reported_by 里；不同语言的各出一条，event 相同。"""
    ok, story, event = grouped(store, now)
    first = {x: ok[group[0]][0]["id"] for group in event for x in group}
    rows = []
    for group in story:
        (i, src, pub, lang, _), rest = ok[group[0]], {}
        if now - pub > timedelta(hours=WINDOW_H):           # 头一条过了窗口，这件事整个下去；不然后来报的那几家会顶上来，同一件事又新挂一次
            continue
        for j, s, *_ in (ok[x] for x in group[1:]):
            if HOUSE.get(s.name, s.name) != HOUSE.get(src.name, src.name):
                rest.setdefault(HOUSE.get(s.name, s.name), {"name": s.name, "url": j["url"]})
        rows.append({"id": i["id"], "title": i["title"], "lang": lang, "url": i["url"],
                     "source": {"name": src.name, "domain": src.hosts[0], "country": src.country},
                     "published_utc": iso(pub), "topic": topic_of(i["title"]),
                     "europa": src.europa or bool(EUROPE.search(i["title"])), "about_europe": bool(EUROPE.search(i["title"])),
                     "n_sources": 1 + len(rest), "also_reported_by": list(rest.values()), "event": first[group[0]]})
    rows.sort(key=lambda e: (e["published_utc"], e["id"]), reverse=True)
    count, out = collections.Counter(), []
    for e in rows:
        count[e["source"]["name"]] += 1
        if count[e["source"]["name"]] <= PER_SITE:
            out.append(e)
    return out


def document(store, now):
    """live.json 的内容。停着的时候 status 是 paused，一条都没有。
    generated_at_utc 是上次收新闻的时间；built_at_utc 是这份文件跟着部署拼出来的时间，由 splice 填，好认出网上是不是新的那一份。"""
    items = listed(store, now) if store.on else []
    return {"api_version": "v1", "status": "live" if store.on else "paused",
            "generated_at_utc": store.state.get("ok") if store.on else None, "built_at_utc": None, "window_hours": WINDOW_H,
            "counts": {"items": len(items), "europa": sum(e["europa"] for e in items)}, "update": UPDATE, "license": LICENSE,
            "topics": {k: dict(zip(("zh", "de", "en"), v)) for k, v in (*TOPICS.items(), ("sonstiges", OTHER))}, "items": items}


def as_json(doc):
    """一条一行：好读，也好看出哪条变了。< 写成 \\u003c：有人把它整段嵌进网页也不会变成代码。"""
    head = json.dumps({k: v for k, v in doc.items() if k != "items"}, ensure_ascii=False, indent=1)
    rows = ",\n".join("  " + json.dumps(e, ensure_ascii=False) for e in doc["items"])
    return (head[:-2] + ',\n "items": [' + (f"\n{rows}\n ]" if rows else "]") + "\n}\n").replace("<", "\\u003c")


def as_xml(doc):
    esc = lambda s: html.escape(str(s), quote=True)
    stamp = lambda s: email.utils.format_datetime(when(s), usegmt=True)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">', "<channel>",
           "<title>KI-Nachrichten · Neueste Meldungen</title>", f"<link>{SITE}/</link>", f"<description>{esc(UPDATE)}</description>",
           f'<atom:link href="{SITE}/api/v1/live.xml" rel="self" type="application/rss+xml"/>', f"<copyright>{esc(LICENSE)}</copyright>"]
    if doc["generated_at_utc"]:
        out.append(f"<lastBuildDate>{stamp(doc['generated_at_utc'])}</lastBuildDate>")
    for e in doc["items"]:
        labels = [doc["topics"][e["topic"]]["en"]] + (["Europa"] if e["europa"] else [])
        out.append(f'<item><title>{esc(e["title"])}</title><link>{esc(e["url"])}</link><guid isPermaLink="false">{esc(e["id"])}</guid>'
                   f'<pubDate>{stamp(e["published_utc"])}</pubDate><dc:creator>{esc(e["source"]["name"])}</dc:creator><dc:language>{esc(e["lang"])}</dc:language>'
                   + "".join(f"<category>{esc(x)}</category>" for x in labels) + "</item>")
    return "\n".join(out + ["</channel>", "</rss>"]) + "\n"


FRONT_H = 24                # 首页小块只放这么多小时以内的


def as_script(doc, now):
    """首页小块的底稿 assets/live-data.js：欧洲的、一天以内的那些，只带小块用得着的几项。
    跟着每次部署写好，页面读到 <main> 开头就有，小块先占好地方，下面的头条不会被顶得跳一下。没有可放的就是 null。"""
    rows = [{k: e[k] for k in ("id", "title", "lang", "url", "source", "published_utc", "europa", "about_europe", "n_sources", "event")}
            for e in doc["items"] if e["europa"] and now - when(e["published_utc"]) < timedelta(hours=FRONT_H)]
    text = "{\"status\": \"live\", \"items\": [\n" + ",\n".join(json.dumps(e, ensure_ascii=False) for e in rows) + "\n]}" if rows else "null"
    return f"window.LIVE_NOW = {text};\n".replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


# ---------- 数据分支 ----------
class Lost(Exception):
    """读写数据分支、叫部署没成。"""


def git(*args, data=None, check=True, env=None):
    try:
        r = subprocess.run(["git", "-C", REPO, *args], input=data, capture_output=True, timeout=90,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})
    except subprocess.TimeoutExpired:
        raise Lost(f"git {args[0]} 超过 90 秒没反应")
    if check and r.returncode:
        raise Lost(f"git {args[0]}：{r.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    return r.stdout.decode("utf-8", "replace") if check else r


ABOUT = """这个分支只放快讯的数据，由 live.yml 写，不和 main 合并。

- `开关.txt`：第一行「开」或「停」，后面是谁、什么时候、为什么
- `条目.json`：最近几天放上网的条目
- `状态.json`：每家来源上次什么时候问的、歇到几点，上次叫部署是什么时候
- `撤下.json`：人撤下过哪些。只有指纹和日期，没有标题和网址；不过期

别手动删这个分支：撤下的名单只存在这儿，删了，撤下过的会重新上网。要去掉历史里的旧标题，用 live 的「清空」。

说明在 main 分支的 README，「快讯」一节。
"""


def sound(name, text):
    """数据分支里一个文件的内容 → 里面的东西。没有这个文件、内容不对，抛 ValueError。"""
    def texts(d):
        return isinstance(d, dict) and all(isinstance(v, str) for v in d.values())
    if text is None:
        raise ValueError("没有这个文件")
    try:
        x = json.loads(text)
    except RecursionError:
        raise ValueError("套得太深")
    if name == "条目.json":
        good = isinstance(x, list) and all(isinstance(i, dict) and all(isinstance(i.get(k), str) for k in ("id", "title", "url", "feed"))
                                           and when(i.get("pub")) and when(i.get("at")) and isinstance(i.get("w", ""), str) for i in x)
    elif name == "撤下.json":
        good = texts(x)
    else:
        part = x.get if isinstance(x, dict) else {}.get
        good = isinstance(x, dict) and texts(part("seen", {})) and texts(part("blocked", {})) and isinstance(part("deploy", {}), dict) \
            and all(isinstance(part(k, {}), dict) and all(isinstance(v, dict) for v in part(k, {}).values()) for k in ("sites", "feeds")) \
            and isinstance(part("fails", []), list) and all(texts(f) and when(f.get("at")) and "why" in f for f in part("fails", []))
    if not good:
        raise ValueError("内容不对")
    return x


def blob(rev, name):
    r = git("cat-file", "blob", f"{rev}:{name}", check=False)
    return r.stdout.decode("utf-8") if r.returncode == 0 else None


def rescue(name, tip):
    """坏了的文件，从这个分支的历史里找回最后一份好的。一份好的都没有就是 None。"""
    with contextlib.suppress(Lost):
        if os.environ.get("GITHUB_ACTIONS"):                # 云端拉下来的只有最新一个提交，历史要另外要
            git("fetch", "-q", "--no-tags", "--depth=500", "origin", f"refs/heads/{BRANCH}", check=False)
        for rev in git("log", "-n", "500", "--format=%H", tip, "--", name, check=False).stdout.decode().split():
            with contextlib.suppress(ValueError):
                return sound(name, blob(rev, name))
    return None


def load(mend=False):
    """数据分支现在的样子。分支还不存在：空的，开关当「停」。
    文件坏了、少了：停着就当空的；开着就抛 Lost，宁可一条不放，也不能把撤下过的又放回去。
    人下命令的时候 mend=True：坏的从历史里换回最后一份好的，换不回来就当空的，命令照样办得成，见 Store.mended。"""
    if not git("ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}").split():
        return EMPTY
    shallow = ["--depth=1"] if os.environ.get("GITHUB_ACTIONS") else []       # 本机的完整克隆不要弄成浅的
    git("fetch", "-q", "--no-tags", *shallow, "origin", f"+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}")
    tip, mended, got = git("rev-parse", f"refs/remotes/origin/{BRANCH}").strip(), [], {}
    try:
        first, _, note = (blob(tip, "开关.txt") or "").partition("\n")
    except ValueError as e:
        if not mend:
            raise Lost(f"数据分支里的 开关.txt 坏了：{e}。点一次「停」或者「开」就会修好")
        first, note = "停", ""
        mended.append("开关.txt（当它是「停」）")
    on = first.strip() == "开"
    for name, none in (("条目.json", []), ("状态.json", {}), ("撤下.json", {})):
        try:
            got[name] = sound(name, blob(tip, name))
        except ValueError as e:
            if mend:
                old = rescue(name, tip)
                got[name] = none if old is None else old
                mended.append(f"{name}（{'换回了历史里最后一份好的' if old is not None else '历史里没有好的，从空的重来' + ('，以前撤下过的请再撤一次' if name == '撤下.json' else '')}）")
            elif on:
                raise Lost(f"数据分支里的 {name} 坏了：{e}。点一次「停」或者「开」就会修好")
            else:
                got[name] = none
    return Store(tip, on, note.strip(), got["条目.json"], got["状态.json"], got["撤下.json"], tuple(mended))


def push(store, message, afresh=False):
    """在 store.tip 上接一个提交推上去。推得上去返回 True；别的任务抢先推了返回 False。不强推。
    afresh 只有「清空」用：起一个没有来历的提交，换掉整个数据分支。只在分支还停在 store.tip 的时候才换得动，别的分支碰不到。"""
    rows = "[\n" + ",\n".join(json.dumps(i, ensure_ascii=False) for i in store.items) + "\n]\n"
    files = {"README.md": ABOUT, "开关.txt": f"{'开' if store.on else '停'}\n{store.note}\n", "条目.json": rows,
             **{name: json.dumps(x, ensure_ascii=False, indent=1, sort_keys=True) + "\n" for name, x in (("状态.json", store.state), ("撤下.json", store.book))}}
    tree = "".join(f"100644 blob {git('hash-object', '-w', '--stdin', data=text.encode()).strip()}\t{name}\0" for name, text in files.items())
    # 一律署 Actions 的机器人：这个分支是公开的，在自己电脑上下命令，也不该把自己的名字和邮箱写进去
    bot = {f"GIT_{who}_{what}": v for who in ("AUTHOR", "COMMITTER") for what, v in (("NAME", CI_BOT_NAME), ("EMAIL", CI_BOT_EMAIL))}
    # 末尾那串随机的字不能省：两个任务同一秒写出一模一样的提交，git 会说「已经是最新的」，两边都以为自己抢到了
    made = git("commit-tree", git("mktree", "-z", data=tree.encode()).strip(), *(["-p", store.tip] if store.tip and not afresh else []),
               "-m", message, "-m", os.urandom(4).hex(), env=bot).strip()
    lease = [f"--force-with-lease=refs/heads/{BRANCH}:{store.tip}"] if afresh else []
    r = git("push", "-q", *lease, "origin", f"{made}:refs/heads/{BRANCH}", check=False)
    if r.returncode == 0:
        return True
    now_at = git("ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}").split()
    if (now_at[0] if now_at else "") != store.tip:
        return False
    raise Lost(f"推不上去：{r.stderr.decode('utf-8', 'replace').strip()[-300:]}")


def save(change, message, mend=False, afresh=False):
    """读最新的 → change(store) 改 → 推。别人抢先推了就从头再来。change 返回 None 表示不用改。返回最后的 Store。"""
    for n in range(8):
        base = load(mend)
        new = change(base)
        if new is None:
            return base
        if push(new, message(new) if callable(message) else message, afresh):
            return new
        time.sleep(random.uniform(0.3, 1.5) * (n + 1))
    raise Lost("一直有别的任务抢先，推了 8 次都没推上去")


# ---------- 部署 ----------
def gap():
    """两次读网站之间歇几秒。"""
    return float(os.environ.get("LIVE_GAP", "10"))


def online(tries=3):
    """网上现在的 live.json；读不到就是 None。带个时间参数绕开缓存。"""
    site = os.environ.get("LIVE_SITE", SITE)
    for n in range(tries):
        with contextlib.suppress(Exception):                # 断在一半、第一行就是乱码，抛的不是 OSError；读不到就是读不到，不能把「停」「撤下」也带崩
            req = urllib.request.Request(f"{site}/api/v1/live.json?t={time.time():.0f}", headers={**radar.UA, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=20) as f:
                doc = json.loads(f.read(5 * 2 ** 20))
            if isinstance(doc, dict) and isinstance(doc.get("items"), list) and all(isinstance(e, dict) for e in doc["items"]):
                return doc
        if n < tries - 1:
            time.sleep(gap())
    return None


def gh(*args):
    try:
        r = subprocess.run(["gh", *args], cwd=REPO, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Lost(f"gh {args[0]} 没跑成：{str(e)[:120]}")
    if r.returncode:
        raise Lost(f"gh {' '.join(args[:3])}：{r.stderr.strip()[-200:]}")
    return r.stdout.strip()


def last_deploy():
    """网站上一次部署是什么时候叫的，不管是谁叫的（每天的正式稿也算）。问不到就当没有。"""
    with contextlib.suppress(Lost):
        return when(gh("run", "list", "--workflow", "pages-deploy.yml", "--limit", "1", "--json", "createdAt", "--jq", ".[0].createdAt"))
    return None


def ask_deploy():
    """叫 pages-deploy 在 main 上跑一次。用 Actions 自带的令牌，不要别的钥匙。"""
    gh("workflow", "run", "pages-deploy.yml", "--ref", "main")


def late(state, shown, now):
    """上次叫的部署生效了没有。生效了、或者还没到看的时候，返回空的；没生效返回一句话。"""
    d = state.get("deploy") or {}
    at = when(d.get("at"))
    if not at or now - at < timedelta(minutes=20):
        return ""
    if shown is None:
        return "读不到网站上的 live.json"
    if d.get("data") and str(shown.get("generated_at_utc") or "") < str(d["data"]):
        return f"{d['at']} 叫的部署没有生效，网上的和该有的不一样。看 pages-deploy 的运行记录"
    return ""


def face(title, url):
    """一条在网上的样子：标题、网址改了一个字，它就变。"""
    return hashlib.sha256(f"{title}|{url}".encode()).hexdigest()[:8]


# ---------- 说给人听 ----------
def tame(s):
    """别家的字写进日志之前：不能让它变成 Actions 的命令，也不能换行。"""
    return re.sub(r"[\r\n]+", " ", str(s)).replace("::", ": :").replace("##[", "# [")


def say(*lines):
    """打进日志，也写到 GitHub 的运行页上。运行页认 Markdown，记号先转义。
    运行页谁都看得到，一放就是几个月，撤下也够不着：所以标题不写进去，只写编号、哪家、几点。"""
    print("\n".join(map(tame, lines)), flush=True)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(re.sub(r"([\\`*_{}\[\]()#!|~@])", r"\\\1", html.escape(tame(s), quote=False)) + "\n\n" for s in lines))


def flag(kind, line):
    """运行页上的红条（error）、黄条（warning）。"""
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::{kind}::{tame(line)}", flush=True)


def named_by(i):
    return BY_FEED[i["feed"]].name if i["feed"] in BY_FEED else i["feed"]


def told(i):
    return f"· {i['id']}　{i['pub'][5:16].replace('T', ' ')}　{named_by(i)}"


CUT = "跑到一半就断了"


def strike(state, started, why):
    """记上这一次的结果。why 是没更新成的原因，更新成了就是空的，前面几次一笔勾销。
    开跑时先记了一笔 CUT，跑完在这儿换成真的；被系统掐掉、来不及换的，就照断了算。"""
    old = [f for f in state.get("fails", []) if f["why"] != CUT or f["at"] < started]
    state["fails"] = [*old, {"at": iso(utcnow()), "why": why}][-10:] if why else []


def enough(state):
    """连着几次没更新成，该停了没有：满了返回一句话，没满就是空的。"""
    fails = state.get("fails", [])
    return f"连着 {FAILS_MAX} 次没更新成：" + "；".join(f"{f['at']} {f['why']}" for f in fails[-FAILS_MAX:]) if len(fails) >= FAILS_MAX else ""


def halted(store, why, now):
    """开关拨到「停」以后的那一份。"""
    return store._replace(on=False, note=f"{iso(now)} 看门停的：{why}")


RESUME = "弄清原因以后再开：Actions → live → Run workflow → 选「开」，或者 gh workflow run live.yml -f action=开"
DEPLOY = "点 Actions → pages-deploy → Run workflow"
BACKUP = f"等不及就用备用办法，整块先停掉：打开 {BRANCH} 分支的 开关.txt，把第一行改成「停」，存下，再{DEPLOY}。"


def reopened():
    """开关是不是又被打开了：是就说出几点、谁，不是就是空的。读不到也当不是。"""
    with contextlib.suppress(Exception):
        store = load()
        return (store.note or "不知道是谁") if store.on else ""
    return ""


def carry_out(clean, done):
    """叫一次部署，再守着网上看，直到看见这之后拼出来的那一份、而且 clean(那一份) 说对了。
    看见了才说生效，返回 0；等满 SETTLE 秒还没有，写明白只差部署、点哪里，变红，返回 1。
    要的是清空、正好有人点了「开」的：照实说，不再等，也变红。"""
    since, began, polls, asked, trouble, shown = iso(utcnow()), time.monotonic(), SETTLE // 20, False, "", None
    for n in range(polls):
        if not asked or n == polls // 2:                    # 没叫成就接着叫；等了一半还没动静，再叫一次
            try:
                ask_deploy()
                asked, trouble = True, ""
            except Lost as e:
                trouble = f"部署没叫成：{e}。"
        time.sleep(2 * gap())
        shown = online(1)
        newer = shown and (shown.get("built_at_utc") or "9") >= since      # 仓里那份空的没有这个时间，也是干净的
        if newer and clean(shown):
            say(f"生效了，等了 {(time.monotonic() - began) / 60:.0f} 分钟：{done}")
            return 0
        over = time.monotonic() - began > SETTLE or n == polls - 1
        if clean is empty and (newer or over) and (note := reopened()):
            why = f"没停住：等着网上清空的时候，开关又被打开了（{note}）。现在是开着的。要停，再点一次「停」。"
            say(why)
            flag("error", why)
            return 1
        if over:
            break
    why = ("还没有生效，只差部署：数据已经改好，网上还是旧的。" if shown else "不知道生效了没有：数据已经改好，网上这会儿读不到。") + f"{DEPLOY}，变绿就好；变红，就是网站的部署坏了，先修它。"
    more = f"守了 {(time.monotonic() - began) / 60:.0f} 分钟。{trouble}"
    say(why, more)
    flag("error", why + more)
    return 1


def empty(doc):
    return not doc["items"]


def stopped(why):
    """看门停下来的：写在运行页上，网上清空，这一次运行变红。"""
    say("快讯停下来了", why, RESUME)
    flag("error", f"快讯停下来了：{why[:400]}")
    carry_out(empty, "网上的快讯清掉了。")
    return 1


# ---------- 定时跑一次 ----------
def run(started):
    """返回 0＝正常，或者只是这一次没成；1＝停下来了，或者该下网的没下来，运行页变红。"""
    store, shown = load(), online()
    hung = shown["items"] if shown else []
    if not store.on:
        say("快讯开关是「停」，什么都没抓。" + (f"上次的记录：{store.note}" if store.note else ""))
        if shown is None:
            say("网站上的 live.json 读不到，没法确认那一块是不是空的。")
            flag("warning", "快讯停着，网站上的 live.json 读不到，没法确认那一块是不是空的")
        return carry_out(empty, f"停着，网上却还挂着 {len(hung)} 条，清掉了。") if hung else 0
    turn, wait, _ = due(store.state, utcnow())
    soon = [w for w in wait if w <= WAIT_MAX]
    if len(soon) > len(turn):
        say(f"离上次问满一小时还差 {max(soon) / 60:.0f} 分钟，等一等：每家一小时最多问一次。")
        time.sleep(max(soon) + 1)

    turn, rest, early, box = [], {}, [], {}

    def claim(s):
        """先记下这一轮要问谁，再去问：两个任务撞上、或者跑到一半断了，同一家也不会一小时里被问两次。"""
        now = utcnow()
        box.update(off=not s.on, halt=s.on and enough(s.state))
        turn[:], early[:], resting = due(s.state, now) if s.on and not box["halt"] else ([], [], {})
        rest.clear(), rest.update(resting)
        if box["halt"]:
            return halted(s, box["halt"], now)
        if not turn:
            return None
        state = json.loads(json.dumps(s.state))
        for _, url in turn:
            state.setdefault("sites", {}).setdefault(radar.site_of(url), {})["asked"] = iso(now)
            state.setdefault("feeds", {}).setdefault(url, {})["asked"] = iso(now)
        return s._replace(state={**state, "fails": [*state.get("fails", []), {"at": iso(now), "why": CUT}]})

    store = save(claim, lambda s: f"快讯 {iso(utcnow())}：" + (f"去问 {len(turn)} 家" if s.on else "停"))
    if box["halt"]:
        return stopped(box["halt"])
    began, replies = time.monotonic(), ask(turn, store.state) if turn else []
    took, now, last = time.monotonic() - began, utcnow(), last_deploy()
    slow = late(store.state, shown, now)

    def merge(s):
        """并进去；够不够格部署、该不该停，都在最新的底子上算。"""
        box.update(off=not s.on, ask=None, held="", out=0)
        if not s.on:
            return None
        new, r = update(s, replies, now, len(rest)) if replies or rest and not early else (s, Round())
        box["round"], state = r, json.loads(json.dumps(new.state))
        deploy = state.get("deploy") or {}
        why = r.halt or "；".join(x for x in (r.trouble, slow if deploy.get("again") else "") if x)      # 部署没生效：先重叫一次，再没生效才算一次没成
        if why or replies:
            strike(state, started, why)
        box.update(why=why, n=len(state.get("fails", [])), halt=r.halt or why and enough(state))
        new = new._replace(state=state)
        if box["halt"]:
            return halted(new, box["halt"], now)
        want = {e["id"]: face(e["title"], e["url"]) for e in listed(new, now)}
        ids = deploy.get("ids")                             # 读不到网站，就当上次叫的部署生效了
        up = {str(e.get("id")): face(e.get("title"), e.get("url")) for e in hung} if shown else ids if isinstance(ids, dict) else {}
        box.update(count=len(want), out=len(still(new, hung)))
        gone = [e for e in hung if str(e.get("id")) not in want and now - (when(e.get("published_utc")) or now) <= timedelta(hours=WINDOW_H)]
        if box["out"] or want and shown and shown.get("status") == "paused":      # 撤下过的还挂在网上；刚点了「开」，网上还写着停：不管一小时一次的规矩，马上叫
            box["ask"] = 0
        elif slow or gone or up and not want or any(up.get(k) != f for k, f in want.items()):      # 有新的、改了标题的、不该再挂的；自然过期的不算
            before = max((t for t in (last, when(deploy.get("at"))) if t), default=None)
            left = DEPLOY_EVERY - (now - before).total_seconds() if before else 0
            if left > 300:
                box["held"] = iso(before)
            else:
                box["ask"] = max(0, left)
        if box["ask"] is not None:
            state["deploy"] = {"at": iso(now + timedelta(seconds=box["ask"])), "data": state.get("ok"), "ids": want, **({"again": True} if slow else {})}
        return new if replies or why or box["ask"] is not None else None

    store = save(merge, lambda s: f"快讯 {iso(now)}：新 {len(box['round'].new)} 条" + ("" if s.on else "，停"))
    if box["off"]:
        say("跑到一半开关被关了，这一轮不放。")
        return 0
    if box["halt"]:
        return stopped(box["halt"])
    r, lines = box["round"], []
    if replies:
        lines.append(f"新 {len(r.new)} 条，网上该有 {box['count']} 条。问了 {r.asked} 家，{r.good} 家答上来，用了 {took:.0f} 秒。" + (f"没成：{'、'.join(r.bad)}。" if r.bad else ""))
    elif early:
        lines.append("离上次问还没满一小时，这一轮不抓。")
    if r.new:
        lines.append("新的来自：" + "、".join(f"{k} {v}" for k, v in collections.Counter(map(named_by, r.new)).most_common()) + "。")
    if rest:
        lines.append(f"在歇着、这一轮没问的：{'、'.join(rest.values())}。")
    if r.dropped:
        lines.append("没放的：" + "、".join(f"{k} {v}" for k, v in r.dropped.most_common()) + "。")
    if r.flood:
        lines.append(f"一家一次来得太多（超过 {FLOOD} 条，或者 {JAM} 条以上挤在十分钟里），这一批没放，{KEEP_DAYS} 天内不收；别的照常：{'、'.join(r.flood)}。")
        flag("warning", f"快讯有来源一次来得太多，这家的这一批没放：{'、'.join(r.flood)}")
    if r.first:
        lines.append(f"头一次收、能放的超过 {FLOOD} 条，只收最新的 {PER_SITE} 条，别的当看过了：{'、'.join(r.first)}。")
    if box["why"]:
        lines.append(f"这一次没更新成，连着第 {box['n']} 次，满 {FAILS_MAX} 次就停：{box['why']}。")
        flag("warning", f"快讯这一次没更新成（连着第 {box['n']} 次）：{box['why']}")
    elif slow:
        lines.append(f"{slow}。{'一小时内刚部署过，下一轮再叫' if box['held'] else '再叫一次'}。")
    if box["held"]:
        lines.append(f"网站 {box['held']} 刚部署过，一小时最多一次，这批新的下一轮再上。")
    elif box["ask"] is None:
        lines.append("没有新东西，不部署。")
    say(*lines)
    if box["out"]:
        return carry_out(lambda doc: not still(store, doc["items"]), f"撤下过的 {box['out']} 条还挂在网上，清掉了。")
    if box["ask"] is not None:
        time.sleep(box["ask"])
        newest = last_deploy()
        if newest and newest > now:
            say("正好有别的部署刚开始，这批跟着它一起上。")
        else:
            try:
                ask_deploy()
                say("叫了部署，生效没有下一轮看。")
            except Lost as e:
                say(f"部署没叫成：{e}。下一轮再叫。")
                flag("warning", f"快讯的部署没叫成：{e}")
    return 0


def still(store, rows):
    """网上的这些条目里，哪些是撤下过的。"""
    return [e for e in rows if banned(store, *(str(e.get(k) or "") for k in ("id", "url", "title")))]


# ---------- 人下的命令 ----------
OURS = {radar.site_of(f"https://{h}") for s in SOURCES for h in s.hosts}


_MD_LINK = re.compile(r"\W*\[(.*)\]\(\s*<?([^\s<>()]+)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)\W*", re.S)      # [字](网址)、[字](网址 "字")
_PHONE = re.compile(r"^(?:m|mobile?|amp)\.(?=[^/]+\.)|(?<=[?&])amp(?:=[^&#]*)?(?=[&#]|$)|/amp/?(?=[?#]|$)", re.I)      # 手机版的网址多出来的：开头的 m.，参数里的 amp，末尾的 /amp


def aim(arg):
    """人贴进来的网址或者编号 → (它可能的几个指纹, 哪家网站)；看不懂的，指纹是空的。填的是编号，网站就是空的。
    认 http 和 https、没写 https://、外头包着尖括号引号、末尾带句号、从地址栏抄来没转码的、大写的编号、Markdown 的 [字](网址)、手机版的网址；带不带 www、末尾有没有斜杠，url_id 本来就不分。"""
    link = _MD_LINK.fullmatch(arg)
    if link:
        label, arg = link.groups()
        if "](" in label or "://" in label and aim(label) != aim(arg):      # 贴了好几个，或者写的是一个网址、连的是另一个：说不准是哪条
            return set(), ""
    s = re.sub(r"\s+", "", arg).strip("<>()[]\"'`“”„«»‹›.,;:!?。，；：！？、")
    if re.fullmatch(r"[0-9a-f]{12}", s, re.I):
        return {s.lower()}, ""
    s = urllib.parse.quote(re.sub(r"^https?://|^//", "", s, flags=re.I), safe="%/:?#@!$&()*+,;=~-._[]")
    host = re.split(r"[/?#]", s)[0].lower()
    urls = [u for u in (clean_url(f"{scheme}://{x}") for x in (s, _PHONE.sub("", s)) for scheme in ("https", "http")) if u]
    if not radar.HOSTNAME.fullmatch(host) or not urls or not urllib.parse.urlsplit(urls[0]).path.strip("/"):      # 只有网站、没有哪一篇的也不算
        return set(), ""
    return {p for u in urls for p in prints(u)}, radar.site_of(f"https://{host}")


def plain(error):
    """出的错，说成一句人看得懂的。"""
    return tame(error)[:300] if isinstance(error, Lost) else f"程序出错 {type(error).__name__}: {tame(error)[:200]}"


def refused(why):
    """人点错了、贴错了：说清楚什么都没动，变红。"""
    say("什么都没动。" + why)
    flag("error", "什么都没动。" + why)
    return 2


def command(name, arg="", who=""):
    now = utcnow()
    stamp = f"{iso(now)} {who or os.environ.get('GITHUB_ACTOR') or '手动'} {name}"
    hit, site = aim(arg) if name == "撤下" else (set(), "")
    if name == "撤下" and not hit:
        return refused("看不出是哪个网址。把原文的网址整个复制过来，或者填 live.json 里那条的 id，再选「撤下」。")
    web = online() if name == "撤下" else None
    hung = web["items"] if web else []
    stray = [{k: str(e.get(k) or "") for k in ("id", "url", "title")} for e in hung if str(e.get("id")) in hit or hit & set(prints(str(e.get("url") or "")))]
    box = {}

    def change(s):
        box.update(gone=[], kin=[], noted=False, fresh=not s.tip)
        same_as_now = s if s.mended else None                                 # 没什么要改的，也把修好的写回去
        if name == "开":                                                      # 前面的账一笔勾销：下一轮当第一次跑，每家整份重读
            return s._replace(on=True, note=stamp, state={**s.state, "fails": [], "deploy": {}, "rules": ""})
        if name == "停":
            return s._replace(on=False, note=stamp) if s.tip else None
        if name == "清空":
            return s._replace(items=[], state={k: s.state[k] for k in ("sites", "seen", "blocked") if k in s.state}) if s.tip else None
        ok, story, event = grouped(s, now)
        if name == "退回":
            last = max((i["at"] for i in s.items), default="")
            take = {i["id"] for i in s.items if i["at"] == last}
        else:
            take = {i["id"] for i in s.items if i["id"] in hit or hit & set(prints(i["url"]))}
        for group in story:                                                   # 撤的是挂在外头的那一条：同一件事别家的也撤，不然马上顶上来
            if ok[group[0]][0]["id"] in take:
                take |= {ok[x][0]["id"] for x in group}
        box["gone"] = [i for i in s.items if i["id"] in take]
        heads = {group[0] for group in story}
        box["kin"] = [ok[x][0] for group in event if any(ok[x][0]["id"] in take for x in group) for x in group if x in heads and ok[x][0]["id"] not in take]
        left = [i for i in s.items if i["id"] not in take]
        out = [*box["gone"], *(e for e in stray if e["id"] not in take)]
        box["noted"] = not out and site in OURS                                # 没找到，网站却是我们收的那几家：先记进名单，免得以后收进来
        if not out and not box["noted"]:
            return same_as_now
        keep = {p for i in left for p in prints(i["url"], i["title"])}        # 留着的里头有标题一模一样的：标题就不记，不然它也跟着没了
        book = {p for i in out for p in (i["id"], *prints(i["url"], i["title"])) if p not in keep} if out else hit
        return s._replace(items=left, book={**s.book, **dict.fromkeys(sorted(book), iso(now))}, state={**s.state, "deploy": {**(s.state.get("deploy") or {}), "at": iso(now)}})

    for n in range(3):
        try:
            store = save(change, f"快讯：{name}", mend=True, afresh=name == "清空")
            break
        except Lost:                                        # 网络打个嗝就停不下来可不行，多试两次
            if n == 2:
                raise
            time.sleep(3 * gap())
    if store.mended:
        say("数据分支里有文件坏了，这次一起修好了：" + "；".join(store.mended))
        flag("warning", "快讯的数据分支里有文件坏了，这次一起修好了：" + "；".join(store.mended))
    if name == "开":
        say("快讯开了，定时自动跑。排的是每小时一次，GitHub 常常晚到，实际一天多次。")
        if box["fresh"]:
            say("数据分支是新建的，撤下的名单从空的开始。要是以前撤下过什么，请再撤一次。")
        with contextlib.suppress(Lost):                     # 排进定时那一队里跑，不和正在跑的撞上
            gh("workflow", "run", "live.yml", "-f", "action=跑一次")
            say("马上先跑一次。")
        return 0
    if name == "停":
        say("开关拨到「停」了，不再抓。" + ("填的网址没用上：要单独撤下它，再点一次，动作选「撤下」。" if arg else ""))
        return carry_out(empty, "网上的快讯清空了。")
    if name == "清空":
        if box["fresh"]:
            return refused("还没有数据分支，没什么可清的。")
        say("数据分支从头开始了：旧提交里的标题都不在这个分支上了，开关、撤下的名单照旧。"
            + ("网上那一块先空着，下一轮重新收。" if store.on else ""))
        return carry_out(lambda doc: True, "网上已经是清空以后拼的那一份。")
    if not box["gone"] and not stray:
        why = "没有可退的。" if name == "退回" \
            else ("没找到这一条：数据里没有，网上也没有，没东西可撤。" if web else "不知道网上还有没有这一条：数据里没有，网站这会儿读不到。过几分钟再点一次「撤下」。") \
            + ("网址先记进撤下的名单了，以后也不会收。" if box["noted"] else "这个网站不是快讯的来源。" if site else "") + ("看看是不是抄错了。" if web or not box["noted"] else "")
        say(why)
        flag("error", why)
        return 1
    say(f"撤下 {len(box['gone']) or len(stray)} 条，以后也不会再收进来。快讯{'照常跑' if store.on else '还停着'}。", *map(told, box["gone"][:40]))
    if box["kin"]:
        say(f"同一件事，网上还有别的语言的 {len(box['kin'])} 条，没有动。要撤，就把编号填进网址那一格，再选「撤下」：", *map(told, box["kin"][:10]))
    return carry_out(lambda doc: not still(store, doc["items"]), "网上已经没有了。")


def splice(site_dir):
    """部署的时候用：往 _site 里写 live.json、live.xml 和首页小块的底稿。停着、没有数据、出了错，都写空的那一份，不影响别的页面。"""
    now, why, store = utcnow(), "", EMPTY
    for n in range(3):
        try:
            store, why = load(), ""
            break
        except (Lost, OSError) as e:
            why = f"读不到快讯数据，这次先空着：{e}"
            if n < 2:
                time.sleep(gap() / 2)
    doc = document(store, now)
    if not fit(as_json(doc) + as_xml(doc)):
        doc, why = document(EMPTY, now), "快讯里有不能往外写的字样，这次先空着"
    doc["built_at_utc"] = iso(now)
    for name, text in (("api/v1/live.json", as_json(doc)), ("api/v1/live.xml", as_xml(doc)), ("assets/live-data.js", as_script(doc, now))):
        path = os.path.join(site_dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)
    ok = when(store.state.get("ok"))
    if store.on and ok and now - ok > timedelta(hours=QUIET_H):      # 定时那条自己没起来，它没法报，只好在这儿说
        flag("warning", f"快讯从 {iso(ok)} 起就没更新过。看 live 的运行记录")
    if why:
        flag("warning", why)
    say(why or (f"拼上快讯 {doc['counts']['items']} 条，欧洲 {doc['counts']['europa']} 条。" if store.on else "快讯停着，放了一份空的。"))
    return 0


def broke(error, started):
    """跑到一半出错也算没更新成：记一笔，满三次就停。连这一笔都记不上，运行页直接变红。"""
    why, box = plain(error), {}

    def change(s):
        state = dict(s.state)
        strike(state, started, why)
        box.update(n=len(state["fails"]), halt=s.on and enough(state))
        new = s._replace(state=state)
        return halted(new, box["halt"], utcnow()) if box["halt"] else new if s.on else None
    try:
        save(change, "快讯：这一次没更新成")
    except Exception as e:
        say("快讯没跑成", why, f"记也记不上：{e}")
        flag("error", f"快讯没跑成：{why}")
        return 1
    if box["halt"]:
        return stopped(box["halt"])
    say(f"这一次没更新成，连着第 {box['n']} 次，满 {FAILS_MAX} 次就停：{why}")
    flag("warning", f"快讯这一次没更新成（连着第 {box['n']} 次）：{why}")
    return 0


def main(argv):
    name, arg = (argv + ["", ""])[:2]
    arg = arg.strip()
    if name in ("跑一次", "开", "退回", "清空") and arg:        # 「撤下」要在单子里往下找，很容易忘了改；这时候照做就是把别的事做了
        return refused(f"填了网址，选的却是「{name}」。要撤下这一条，动作选「撤下」再点一次；真要「{name}」，就把网址那一格空着。")
    if name == "撤下" and not arg:
        return refused("选了「撤下」，网址那一格却是空的。把要撤的那条的原文网址填进去，再点一次。")
    if name == "跑一次":
        started = iso(utcnow())
        try:
            return run(started)
        except Exception as e:
            return broke(e, started)
    if name in ("开", "停", "退回", "撤下", "清空"):
        try:
            return command(name, arg)
        except Exception as e:                              # 不管什么错，都先说现在什么样，再说点哪里，原因放最后
            lines = [f"「{name}」没办成{'，网上没变' if isinstance(e, Lost) else ''}。过几分钟再点一次「{name}」。"]
            if name != "开":                                # 没开成的，不用教怎么停
                lines.append(BACKUP)
            if name in ("撤下", "退回"):                     # 备用办法停的是整块；没撤成的还没记下来，一开就回来
                lines[-1] += f"以后要再开，先补点一次「{name}」，再点「开」，不然{'这一条' if name == '撤下' else '这一批'}会回来。"
            lines.append(f"原因：{plain(e)}")
            say(*lines)
            flag("error", "".join(lines))
            return 1
    if name == "拼" and arg:
        return splice(arg)
    if name == "看":
        store = load()
        for e in listed(store, utcnow()):
            more = f"，{e['n_sources']} 家在报" if e["n_sources"] > 1 else ""
            print(tame(f"{e['published_utc'][5:16].replace('T', ' ')} {'欧' if e['europa'] else '　'} {e['title']}（{e['source']['name']}，{TOPICS.get(e['topic'], OTHER)[0]}{more}）{e['id']}"))
        print(f"开关：{'开' if store.on else '停'}　{store.note}")
        return 0
    print("用法：python3 快讯/快讯.py 跑一次 | 拼 目录 | 看 | 开 | 停 | 退回 | 撤下 网址 | 清空")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
