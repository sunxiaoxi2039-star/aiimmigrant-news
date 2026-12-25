#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 摘要抓取器 —— 从雷达的 RSS 信源里取「摘要正文」，喂给打分和中文加工。只有标题的话，卡片只能复述标题。
#   雷达刚抓过的订阅源用它存下来的原文，不再下载第二遍；单独跑的时候自己抓。
#   抓取（总时限、几家网站一起抓、按声明的编码解）和停用名单用雷达那一份，见 雷达/抢跑雷达.py。
# 抓取礼节：ETag/Last-Modified 条件请求、同一家网站排队抓、单源失败不拖全轮。全部免费公开 RSS，零 Key。
# 产物：产物/摘要缓存.json
#   {"generated_at":..., "feeds":{feed_url:{etag,last_modified,fetched_at,n}},
#    "urls":{norm_url: 摘要正文(≤SUMMARY_MAX)}, "failures":[...]}
# 用法：
#   /opt/homebrew/bin/python3 摘要抓取器.py            # 刷新缓存（条件请求，304 不重解析）
#   /opt/homebrew/bin/python3 摘要抓取器.py --fresh    # 无视 ETag 全量重拉
# 管线消费：load() 只读（绝不联网），body_for() 给出 条目→正文 的统一出口。
import itertools, json, os, re, sys, time
from datetime import datetime, timedelta, timezone

from 共用 import PROJ, RADAR_DATA, WORK, norm_url, flat, norm_for_match, strip_html_stable, to_utc

CACHE_FILE = os.path.join(WORK, "摘要缓存.json")
SUMMARY_MAX = 1500          # 防爆上下文：正文截前 1500 字符（军令口径）
MIN_USEFUL = 40             # 比这还短的"摘要"基本是标题复读，不进缓存
# 进仓缓存的体积上界：三天没在订阅源里再见到的条目就清掉（写卡只用三天内发布的）。过期重拉只是普通 HTTP 请求，不花钱。
KEEP_DAYS = 3
URL_TTL_H = KEEP_DAYS * 24

REFRESH_LIMIT = 300         # 全部来源一共最多抓几秒

# (信源名, feed URL) —— 只含雷达既有 RSS 路；HTML 差分通道（Anthropic/Mistral 等）无摘要可拉，不在此列
FEEDS = [
    ("OpenAI", "https://openai.com/news/rss.xml"),
    ("HuggingFace博客", "https://huggingface.co/blog/feed.xml"),
    ("通义Qwen博客", "https://qwenlm.github.io/blog/index.xml"),
    ("DeepMind", "https://deepmind.google/blog/rss.xml"),
    ("Google AI", "https://blog.google/innovation-and-ai/technology/ai/rss/"),
    ("微软AI", "https://news.microsoft.com/source/topics/ai/feed/"),
    ("GitHub官方博客", "https://github.blog/ai-and-ml/feed/"),
    ("NVIDIA生成式AI", "https://developer.nvidia.com/blog/category/generative-ai/feed/"),
    ("宝玉博客", "https://baoyu.io/feed.xml"),
    ("Claude Code Release", "https://github.com/anthropics/claude-code/releases.atom"),
    ("Claude.dev", "https://claude.dev/rss.xml"),
    ("OpenAI Skills动态", "https://github.com/openai/skills/commits/main.atom"),
    ("IT之家", "https://www.ithome.com/rss/"),
    ("TheVerge-AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
    ("heise", "https://www.heise.de/rss/heise-atom.xml"),
    ("t3n", "https://t3n.de/rss.xml"),
    ("Golem", "https://www.golem.de/rss.php"),
    ("Tech.eu", "https://tech.eu/feed/"),
    ("TheRegister", "https://www.theregister.com/headlines.atom"),
    ("Sifted", "https://sifted.eu/feed"),
    ("欧洲央行ECB", "https://www.ecb.europa.eu/rss/press.html"),
    ("SAP新闻室", "https://news.sap.com/feed/"),
    ("Bosch新闻室", "https://www.bosch-presse.de/pressblog/de/rss.xml"),
    ("Bitkom协会", "https://www.bitkom.org/rss.xml"),
    ("量子位", "https://www.qbitai.com/feed"),
    ("MarkTechPost", "https://www.marktechpost.com/feed/"),
    ("The Decoder", "https://the-decoder.com/feed/"),
]

# 文字是别人的，这份缓存又跟着影子分支公开，所以只留雷达收下、KEEP_DAYS 天内发布的条目，够用就行。
# 雷达后来接的来源留得更短：只留他们自己写的导语，最多 SHORT_MAX 个字符（和台账备注、页面引句同一个上限）。
# 综合大报和企业新闻室直接用雷达的名单，另外这些是官方博客、从业者博客和营销媒体。
SHORT_MAX = 200
SHORT_NAMES = ("Lex中文精读(乔木)", "GoogleDevelopers", "Databricks", "MicrosoftResearch", "MIT News AI", "Sierra",
               "TogetherAI", "AI as Normal Technology", "EmbraceTheRed", "TomTunguz", "Cursor Changelog", "METR",
               "HamelHusain", "Midjourney Updates", "SakanaAI", "HubSpot-Marketing", "AdExchanger")


def _strip_html(s):
    """CDATA/HTML → 纯文本。D3 #2 顺序修复 + D4 修复包升级：
    剥标签/解实体循环至稳定（≤3 轮，多重转义收口）+ 行内标签替空串/块标签替空格
    （治「( ANTHROPIC_BASE_URL )」空格伪迹）+ 反例保护（「a &lt; b」类合法裸 < 不被剥）。
    实现收口在 共用.strip_html_stable（正文抽取器同用一套规则）。"""
    return strip_html_stable(s)


def parse_feed(xml, short=False, top=None):
    """RSS/Atom → [(url, title, 摘要正文)]，只看前 top 条。摘要取 description/content/summary 中最长者；
    short：只取导语 description/summary，不碰全文。"""
    out = []
    blocks = lambda tag: itertools.islice(re.finditer(rf"<{tag}\b[^>]*>(.*?)</{tag}>", xml, re.S), top)

    def _link_of(block, atom):
        if atom:
            pairs = []
            for attrs in re.findall(r"<link([^>]*)(?:/>|>)", block):
                href = re.search(r'href="([^"]+)"', attrs)
                rel = re.search(r'rel="([^"]+)"', attrs)
                if href:
                    pairs.append((href.group(1).strip(), rel.group(1) if rel else ""))
            alt = [h for h, r in pairs if r == "alternate"]
            return (alt or [h for h, _ in pairs] or [""])[0]
        m = re.search(r"<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>", block, re.S)
        if m:
            return m.group(1).strip()
        m = re.search(r"<guid[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</guid>", block, re.S)
        return m.group(1).strip() if m else ""

    def _text(block, tag):
        m = re.search(rf"<{tag}(?: [^>]*)?>(.*?)</{tag}>", block, re.S | re.I)
        return m.group(1) if m else ""

    for m in blocks("item"):
        b = m.group(1)
        title = _strip_html(_text(b, "title"))
        desc = max((_strip_html(_text(b, t)) for t in
                    (("description",) if short else ("description", "content:encoded", "encoded"))), key=len)
        out.append((_link_of(b, False), title, desc))
    if not out:  # Atom
        for m in blocks("entry"):
            b = m.group(1)
            title = _strip_html(_text(b, "title"))
            summ = max((_strip_html(_text(b, t)) for t in (("summary",) if short else ("summary", "content"))), key=len)
            out.append((_link_of(b, True), title, summ))
    return out


def _radar():
    """雷达模块。用到才导入：只读缓存的那几步不需要它。"""
    path = os.path.join(PROJ, "雷达")
    if path not in sys.path:
        sys.path.append(path)
    import 抢跑雷达
    return 抢跑雷达


def _radar_recent(days=KEEP_DAYS):
    """雷达收下的、这几天发布的条目：{规范网址}。没写发布时间的，按雷达第一次见到它的时间算。台账读不出来返回 None。"""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    try:
        with open(os.path.join(RADAR_DATA, "抢跑台账.json"), encoding="utf-8") as f:
            items = json.load(f)["items"].values()
        return {norm_url(it.get("url")) for it in items if (to_utc(it.get("pub") or it.get("when")) or since) > since}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print("  雷达台账读不出来，后来接的来源这一轮不留导语:", repr(e)[:120])
        return None


def _handover(radar):
    """雷达刚留下的东西：(订阅源的原文 {网址: Page 或异常}, 上一轮的摘要缓存)。读完就删。
    没有、读不出来、放了超过一小时，都当没有：原文自己去抓，缓存用手上这份。"""
    path = os.path.join(RADAR_DATA, radar.HANDOVER)
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        os.remove(path)
        if time.time() - d["when"] < 3600:
            return {u: radar.Page(*p) if isinstance(p, list) else RuntimeError(p) for u, p in d["pages"].items()}, d["cache"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return {}, {}


def _clip(text, n):
    """最多 n 个字符，尽量不从单词中间切断。"""
    if len(text) <= n:
        return text
    cut = text[:n + 1].rfind(" ")
    return text[:cut if cut > n // 2 else n].rstrip()


def refresh(force=False):
    """刷新摘要缓存。雷达刚抓过的用它的原文；没有的自己带着 ETag 问一遍，没变的（304）和没抓到的都沿用旧缓存。
    只留导语的那些每次整份拿：要留哪几条得看这一轮的台账，对方没变不等于我们不用重挑。"""
    radar, cache = _radar(), load()
    pages, last = _handover(radar)
    if (last.get("generated_at") or "") > (cache.get("generated_at") or "") and isinstance(last.get("urls"), dict):
        cache = last                               # 上一轮的比手上这份新：早几个小时抓到的条目，导语在它那里
    feeds_meta = cache.get("feeds", {})
    urls = cache.get("urls", {})
    url_times = dict(cache.get("url_times") or {})   # M6：TTL 剪枝的时间账
    round_keys = set()
    failures = []
    short = {n for n in radar.GENERAL_NEWS_SOURCES if "gnews" not in n} | set(SHORT_NAMES)      # 检索桥的导语只是一串链接，不要
    feeds = [(n, u, False) for n, u in FEEDS] + [(n, u, True) for n, u, _ in radar.RSS_FEEDS if n in short]
    feeds = [f for f in feeds if f[0] not in radar.DISABLED_SOURCES]
    recent, ask = _radar_recent(), {}
    for _, u, is_short in feeds:
        meta = {} if force or is_short else feeds_meta.get(u) or {}
        ask[u] = {k: v for k, v in (("If-None-Match", meta.get("etag")), ("If-Modified-Since", meta.get("last_modified"))) if v}
    todo = [u for _, u, _ in feeds if force or u not in pages]
    pages.update(zip(todo, radar.fetch_all(todo, REFRESH_LIMIT, headers=ask)))
    for name, feed_url, is_short in feeds:
        page = pages[feed_url]
        meta, stamp = feeds_meta.get(feed_url, {}), datetime.now().isoformat(timespec="seconds")
        if isinstance(page, Exception):
            failures.append(f"{name}: {str(page)[:90]}")
            print(f"  {name}: 失败（跳过，用旧缓存） {str(page)[:90]}", flush=True)
            continue
        if page.status == 304:
            feeds_meta[feed_url] = dict(meta, fetched_at=stamp)
            print(f"  {name}: 304 未变（{meta.get('n', '?')} 条缓存沿用）", flush=True)
            continue
        items, n = parse_feed(page.text, is_short, radar.ENTRIES_MAX), 0
        for u, title, desc in items:
            if not u or len(desc) < MIN_USEFUL:
                continue
            if desc == title or norm_for_eq(desc) == norm_for_eq(title):
                continue  # 摘要=标题复读，喂了等于没喂
            key = norm_url(u)
            if key and key not in round_keys and (not is_short if recent is None else key in recent):
                urls[key] = _clip(desc, SHORT_MAX) if is_short else desc[:SUMMARY_MAX]
                round_keys.add(key)
                n += 1
        feeds_meta[feed_url] = {"etag": page.etag, "last_modified": page.modified, "fetched_at": stamp, "n": n}
        print(f"  {name}: {len(items)} 条 → 有效摘要 {n}", flush=True)
    # 这一轮还看得见的刷新时间戳，过期的清掉（进仓体积上界）
    _now = datetime.now()
    for k in round_keys:
        url_times[k] = _now.isoformat(timespec="seconds")
    urls, url_times = _prune_urls(urls, url_times, _now)
    payload = {"generated_at": datetime.now().isoformat(timespec="seconds"),
               "feeds": feeds_meta, "urls": urls, "url_times": url_times, "failures": failures}
    os.makedirs(WORK, exist_ok=True)
    with open(CACHE_FILE + ".tmp", "w", encoding="utf-8") as f:      # 先写临时文件再换名，中途停掉也不留半截
        json.dump(payload, f, ensure_ascii=False)
    os.replace(CACHE_FILE + ".tmp", CACHE_FILE)
    print(f"摘要缓存 → {CACHE_FILE}（可匹配 URL {len(urls)} 个；失败 {len(failures)} 路）")
    return payload


def norm_for_eq(s):
    return norm_for_match(s)


def _prune_urls(urls, times, now=None):
    """urls 按 url_times 剪枝，过了 URL_TTL_H 小时的不留（进仓缓存体积上界）。
    无时间戳的旧条目按 now 记——迁移宽限一轮，下一轮起自然到期。返回 (kept_urls, kept_times)。"""
    now = now or datetime.now()
    cutoff = now - timedelta(hours=URL_TTL_H)
    kept, kept_times = {}, {}
    for k, v in urls.items():
        try:
            dt = datetime.fromisoformat(times[k]) if times.get(k) else now
        except (ValueError, TypeError):
            dt = now
        if dt >= cutoff:
            kept[k] = v
            kept_times[k] = dt.isoformat(timespec="seconds")
    return kept, kept_times


def load():
    """只读加载缓存（管线用；绝不联网）。坏文件/缺文件返回空结构。"""
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            c = json.load(f)
        if isinstance(c, dict) and isinstance(c.get("urls"), dict):
            return c
    except Exception:
        pass
    return {"generated_at": None, "feeds": {}, "urls": {}, "failures": []}


def body_for(item):
    """条目 → 正文出口：优先抓到的 RSS 摘要，回填 note 兜底，≤SUMMARY_MAX。
    （取不到正文的条目返回空串，管线行为同 D1——军令：取不到的保持现状）"""
    u = norm_url(item.get("url", ""))
    summ = (u and load()["urls"].get(u)) or ""
    if summ:
        return summ[:SUMMARY_MAX]
    return flat(item.get("note", ""))[:SUMMARY_MAX]


if __name__ == "__main__":
    refresh(force="--fresh" in sys.argv)
