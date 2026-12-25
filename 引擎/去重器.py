#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 去重器 —— 两层聚类：URL 规范化（同链合并）+ 标题 Jaccard 相似度（同事件合并）
# 设计原则：宁漏勿误杀（漏合并只损失一次"多源报道"计数，误杀会把两个事件合成一个假事件）
# 语言适配：英文/德文用词 token 集，中文用字符 bigram 集（中文没有天然分词）
import difflib, re
from 共用 import norm_url, tokens_en, tokens_zh, versions_of, jaccard, host_of, flat
from datetime import datetime, timezone

TIER_ORDER = {"T1": 0, "T1.5": 1, "T2": 2, "DROP": 3}

def _lang_of(title):
    cjk = sum(1 for c in title or "" if "\u4e00" <= c <= "\u9fff")
    return "zh" if cjk >= max(2, len(title or "") * 0.15) else "en"

AGGREGATORS = ("news.google.com",)      # 聚合站：给的是跳转链接，各家媒体的稿子都挂在它一个域名下
_TAIL = re.compile(r"\s+[-–—|]\s+(?:(?!\s[-–—|]\s).){1,80}$")
_PREFIX = re.compile(r"^(?:\[[^\]]{1,60}\]\s*)+")
_SMALL = frozenset("s to for the an and of in on at with by from is are its as der die das den dem des ein eine einen und mit von vom im am auf zu zum zur bei ist sind".split())      # 虚词不一样，不算不一样
_HAN = re.compile(r"[\u4e00-\u9fff]")
_WORD = re.compile(r"[\u4e00-\u9fff]|[^\W_\u4e00-\u9fff]+(?:[.-][^\W_\u4e00-\u9fff]+)*")      # 中文一个字一个，别的一个词一个

def _bare(it):
    """比标题用的那一段：去掉前面的「[来源名]」；聚合站的再去掉末尾的媒体名。
    只剩版本号的（v2.1.354）留着来源名，免得把两家的同一个版本号当成一件事。"""
    whole = flat(it.get("title", ""))
    t = _PREFIX.sub("", whole)
    if not re.search(r"[^\W\d_]{2}", t):
        return whole
    return _TAIL.sub("", t) if host_of(it.get("url", "")) in AGGREGATORS else t

def _tok(title):
    return tokens_zh(title) if _lang_of(title) == "zh" else tokens_en(title)

def _swapped(a, b):
    """两条标题对齐了看，同一个位置上换掉的是什么。2：名字或数字换了一个（Zalando 换成 Otto、腾讯 换成 百度、40 换成 50）；
    1：别的实词换了一个（stoppt 换成 erlaubt）；0：没有换，只是多几个词、少几个词、挪了位置。"""
    def own(part, there, text):                             # 这一段里，另一条标题没有的：[(词, 是不是名字或数字)]。中文看不出哪个是名字，换了两个字以上就当是
        run = "".join(w for w in part if _HAN.match(w))
        return [(w, not w[0].islower()) for w in part if not _HAN.match(w) and low(w) not in there and w.lower() not in _SMALL] + [(run, True)] * (len(run) > 1 and run not in text)
    low = lambda w: w.lower().rstrip("s") or w              # 末尾的 s 不算：Anthropics 和 Anthropic 是同一家
    x, y = _WORD.findall(a), _WORD.findall(b)
    low_x, low_y, worst = list(map(low, x)), list(map(low, y)), 0
    for op, i, j, k, l in difflib.SequenceMatcher(None, low_x, low_y, autojunk=False).get_opcodes():
        if op == "replace":
            one, two = own(x[i:j], low_y, "".join(y)), own(y[k:l], low_x, "".join(x))
            if one and two:
                worst = max(worst, 2 if any(n for _, n in one) and any(n for _, n in two) else 1)
    return worst

def _need(a, b, low):
    """两条标题要像到几成才算同一件事：平常是 low；有实词换了一个，0.8；名字、数字换了一个，多半是两件事，再像也不并。
    只是冒号前面的栏目词不同（Datenschutz: …、Smartglasses: …），后面一整句一字不差的，不算换。"""
    la, lb = (_tok(t.partition(": ")[2]) for t in (a, b))
    return low if la == lb and len(la) >= 6 else (low, max(low, 0.8), 2)[_swapped(a, b)]

def _twice(a, b, toks):
    """同一家网站把一篇挂了两个网址：标题一字不差。太短的不算，每期都叫同一个名字的栏目也长这样。"""
    return a.casefold() == b.casefold() and len(toks) >= (10 if _lang_of(a) == "zh" else 5)

def cluster(items, jaccard_threshold=0.6, window_hours=48):
    """items: [{title,url,src,tier,pub_utc(datetime),...}] → list of clusters
    cluster = {rep(代表条目), members[...]}，代表=直达原文的优先 → T1 最优先 → pub 最新。
    合并条件（两条之间，满足其一）：
      A. norm_url 相同（同链）
      B. 标题 Jaccard ≥ 阈值（同一个位置上换了词的更严，见 _need） 且 |pub 差| ≤ 窗口 且 不同 host（聚合站除外）
      C. 同 host、标题一字不差、两条都有发布时间且 |pub 差| ≤ 窗口（见 _twice）；别的同 host 不同 URL 视为不同文章，防误杀
    几条连着并的时候，几乎一样、只换了名字的两条不进同一堆。
    pub 缺失时只走 A（保守）。"""
    n = len(items)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # A 层：URL 规范化
    by_url = {}
    for i, it in enumerate(items):
        u = norm_url(it.get("url", ""))
        if u in by_url:
            union(i, by_url[u])
        else:
            by_url[u] = i

    # B 层：标题相似（先按 URL 簇取代表文本再比，减少 O(n²) 里的重复计算）
    reps = {}
    for i in range(n):
        reps.setdefault(find(i), []).append(i)
    rep_list = sorted(reps.keys())
    bare = {r: _bare(items[r]) for r in rep_list}
    toks = {r: _tok(bare[r]) for r in rep_list}
    pubs = {r: items[r].get("pub_utc") for r in rep_list}
    hosts = {r: host_of(items[r].get("url", "")) for r in rep_list}
    vers = {r: versions_of(items[r].get("title", "")) for r in rep_list}
    links, apart = [], set()                                # 够得上同一件事的；几乎一样、只换了名字的（两件事）
    for a_pos in range(len(rep_list)):
        ra = rep_list[a_pos]
        for b_pos in range(a_pos + 1, len(rep_list)):
            rb = rep_list[b_pos]
            ha, hb = hosts[ra], hosts[rb]
            pa, pb = pubs[ra], pubs[rb]
            if not ha or not hb or ha == hb and ha not in AGGREGATORS and not (pa and pb and _twice(bare[ra], bare[rb], toks[ra])):
                continue  # 同 host 只认一字不差的（防误杀）；无 host 的条目跳过 B 层
            if pa is not None and pb is not None and abs((pa - pb).total_seconds()) > window_hours * 3600:
                continue
            # 版本号互斥（防误杀硬规则）：两个标题都带版本号但无一相同 → 必是不同事件
            va, vb = vers[ra], vers[rb]
            if va and vb and not (va & vb):
                continue
            # 中英跨语标题 token 几乎不重叠，额外用数字指纹比对（版本号/关键数字相同才近似）
            ja = jaccard(toks[ra], toks[rb])
            need = _need(bare[ra], bare[rb], jaccard_threshold) if ja >= jaccard_threshold else 2
            if ja >= need or ha != hb and _num_fingerprint_match(items[ra], items[rb]):
                links.append((-ja, ra, rb))
            elif need == 2 and ja >= jaccard_threshold:
                apart.add((ra, rb))
    team = {r: {r} for r in rep_list}
    for _, ra, rb in sorted(links):                         # 从最像的并起。两堆里有一对只换了名字的就不并，免得中间一条点了两家的，把两件事牵成一件
        a, b = find(ra), find(rb)
        if a != b and not any((min(x, y), max(x, y)) in apart for x in team[a] for y in team[b]):
            union(a, b)
            team[a] |= team.pop(b)

    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    clusters = []
    for members in groups.values():
        # 代表：直达原文的优先，再看 tier 最小值，同 tier 取 pub 最新
        def rank(i):
            it = items[i]
            return (host_of(it.get("url", "")) in AGGREGATORS,
                    TIER_ORDER.get(it.get("tier", "T2"), 2),
                    -(it.get("pub_utc") or datetime.min.replace(tzinfo=timezone.utc)).timestamp())
        rep = min(members, key=rank)
        clusters.append({"rep": rep, "members": sorted(members)})
    return clusters

def _num_fingerprint_match(a, b):
    """跨语言同事件兜底：标题中的数字集合（版本号/参数量/金额）≥2 个相同数字，
    且存在共享的版本样式数字（x.y）。门槛刻意苛刻：单一数字相同太容易误杀。"""
    def nums(t):
        return set(re.findall(r"\d+(?:\.\d+)?", t or ""))
    def ver(t):
        return set(re.findall(r"\d+\.\d+", t or ""))
    na, nb = nums(a.get("title", "")), nums(b.get("title", ""))
    if len(na & nb) < 2:
        return False
    return bool(ver(a.get("title", "")) & ver(b.get("title", "")))

def merge_info(items, members):
    """簇属性：最早 published、最早 first_seen、去重后源列表。"""
    pubs = [items[i]["pub_utc"] for i in members if items[i].get("pub_utc")]
    firsts = [items[i].get("first_seen_utc") for i in members if items[i].get("first_seen_utc")]
    return {
        "published_utc": min(pubs) if pubs else None,
        "first_seen_utc": min(firsts) if firsts else None,
        "n_sources": len({items[i].get("src") for i in members}),
    }
