#!/usr/bin/env python3
"""热度怎么来的：从抓取台账里一条一条数出来，不估、不编。

算法和 设计/2026-12-24-改版/数据包/hitze.py 一样，一个数都没变。只有三样不再写死在代码里：
    台账是哪一份、「现在」是几点        调用的人给
    哪些报道说的是同一件事              来自当天的答题（Urteil.ereignisse）
    哪几条其实和 AI 无关、题材归错了    来自当天的答题（Urteil.keine_ki、Urteil.korrektur）

一、一天是什么
    不是日历上的一天，而是 24 小时的一段。最后一段正好停在「现在」，往前推七段。

二、题材热度（每天）
    这一段里写过 AI 的来源，有百分之几写了这个题材。一家一天发十条也只算一家。一条报道最多算进三个题材。
    只数「能前后对比的来源」：它的抓取记录要能往回看满 48 小时。

三、升和降
    最后一段减去前一段，差几个百分点。两段里至少有一段要有三家在写，不然只是碰巧。

四、最热的十件事
    这里所有来源都算。每家只算一次，用它最近的那一条：刚发时 10 分，每过 24 小时减一半，加起来就是热度。
    七个走势点：从 48 小时前到现在，每 8 小时一个。
    新：第一条报道就在最近 24 小时里。降温：现在的热度不到七个点里最高那个的四分之三。其余算正热。

只写了日期、没写几点的内容（多是公司博客）不算，因为分不清先后。
"""
import collections, dataclasses, datetime as dt, html, json, os, re
from zoneinfo import ZoneInfo

HIER = os.path.dirname(os.path.abspath(__file__))
UTC = dt.timezone.utc
BERLIN = ZoneInfo('Europe/Berlin')

# ---------------------------------------------------------------- 题材
THEMEN = [
    ('modelle',    '模型发布'), ('agenten', '智能体'),     ('chips', '芯片算力'),   ('roboter', '机器人'),
    ('recht',      '法规与法院'), ('eu', '欧盟'),          ('geld', '融资并购'),    ('arbeit', '裁员与就业'),
    ('opensource', '开源'),     ('sicherheit', '安全与隐私'), ('medizin', '医疗'),  ('bildung', '教育'),
    ('medien',     '影像音乐'), ('auto', '汽车工业'),      ('forschung', '论文研究'), ('china', '中国'),
    ('marketing',  '营销与电商'),
]

def w(s):
    """拉丁字母的整词匹配，不会把 Maintain 当成 AI。"""
    return r'(?<![A-Za-zÀ-ÿ])(?:' + s + r')(?![A-Za-zÀ-ÿ])'

REGELN = {
    'recht': w(r'courts?|Gericht\w*|Klage\w*|lawsuits?|sues?|judge|juges|settles?|settlement|Behörde\w*|agency|regulat\w*|Regulierung|antitrust|competition regulator|inculp\w+|droits? d.auteur|Congress\w*|bill|probes?|Exportkontroll\w*|export controls?|exportations?|moratorium|complaints|Beschwerde\w*|federal') + r'|监管|法规|法院|起诉|专属机构|trade war|Trump warns',
    'eu': w(r'Europa|Europas|Europe|Europe.s|European|Europäisch\w*|l.Europe|EU|ECB|EZB|DSA') + r'|欧盟|欧洲',
    'chips': w(r'chips?|Chipkrise|US-Chips|puces|GPUs?|Halbleiter|Infineon|Nvidia|TSMC|ASML|data cent(?:er|re)s?|Jensen Huang|Etched|TOPS|Jetson|seltene Erden|Seltene Erden|Trainium|EFAv5|Rechenzentr\w*|Memory-centric') + r'|英伟达|黄仁勋|芯片|算力|国产GPU|昇腾|主控|存储厂商|百舸',
    'roboter': w(r'robots?|Roboter\w*|robotics|humanoid\w*|embodied|Embodied|Robot-Use|Manipulation|Super Humanoid|Microduck') + r'|机器人|具身|宇树|本末科技|动作模型|数据工厂',
    'auto': w(r'Robotaxis?|Robotaxi-Pläne|Fahrerlose|Taxis|Testfahrten|Tesla|Auto\w*industrie|autonomous vehicles?|Kia-Manager|MG Motor') + r'|造车|上车|实车|汽车|驾驶|AIVA|假路|真路|蔚来',
    'medizin': w(r'medical|medicine|Biomedicine|biolog\w+|drug|genetic|Scalpel|Patientenakte|physicians?') + r'|医疗|医生|医学|新药|健康',
    'bildung': w(r'schools?|students?|Schüler\w*|Schule\w*') + r'|教育|高校',
    'arbeit': w(r'layoffs?|Nachwuchs\w*|Junior-Entwickler|jobs?|Job Titles|labor shortage|workforce|hiring|employee|grève|Mitarbeit\w*|future of work') + r'|裁员|就业|员工|人才|打工人|一人公司',
    'geld': w(r'acquire[sd]?|to buy|buys|acquisition|raising|deals?|Deals?|bn|valuations?|VCs?|investors?|Investment|funding|Startup\w*|startups?|Börse\w*|billions|Y Combinator') + r'|融资|收购|并购|腰斩|股权|投资|订单|创业',
    'opensource': w(r'open[- ]sources?d?|Open-Sourced|open-sources|Open-Weight|open weights?|INTELLECT-4|Intellect-4|OpenFrame|LFM3|Qwen4') + r'|开源',
    'sicherheit': w(r'cyber\w*|Cyber\w*|security|cyberattack\w*|cyberattaques\w*|hack\w*|hacking|Datenschutz\w*|privacy|oversight|Überprüfung|safeguards?|guardrails?|rogue|prompt injection|Prompt Injection|safety|evad\w+|dérapages|surveillance|Drohnen|drones|Drone swarm|EIM-1|wedding|consciousness|shadow company|jailbreak\w*|pacing|AI threats|chaotic|gefährlich\w*|risk to human control|Schatten-KI') + r'|安全|隐私|失控|叫停|暂停|停止输出|紧急|预警|超级智能|曝光！5万',
    'forschung': w(r'papers?|proofs?|math\w*|Mathemat\w*|science|scientists?|research\w*|Forschung\w*|physicists?|hypothes[ei]s|Conjectures?|Benchmark\w*|Learning|Lean|NMR|quantum|Quantencomputer') + r'|论文|科研|研究|证明|猜想|千禧年|数学|量子|AI4S',
    'medien': w(r'music|songs?|chansons?|audio|video|videos|Video-KI|Animating|animation\w*|Spiel|game|games|Space Invaders|KI-Inhalten|AI-generated content|voice|Voice|creators?|publishers?|Muse Realtime|authors|Speech\w*|film|Steam') + r'|视频|短视频|好莱坞|音乐|影像|像素|可灵|AIGC|内容杠杆|世界模型',
    'marketing': w(r'Ads?|advertis\w*|Marketing|marketers|SEO|AEO|GEO|AI Search|Search|Suche|AI Mode|AI Overviews|Werbegeschäft|brands?|Brand|shopping|Shopping|WhatsApp|visibility|Visibility|traffic|Display|programmatic|Customer Experience|Sales|Reddit') + r'|营销|电商|广告|投放|增长|售前|付费墙',
    'agenten': w(r'agents?|Agents?|KI-Agent\w*|agentic|Agentic|Multi-Agenten\w*|Claude Code|Copilot|Codex|Devin|Muses?|vibe\w*|Vibe\w*|Cherny|Skydive|coding|AgentCore|Persistent Mode|Agent-\w+') + r'|智能体|Agent|代理|龙虾|超级员工|自动模式|编程工具',
    'modelle': w(r'GPT[-‑ ]?6[.\d]*\w*|GPT[-‑]Ada|GPT[-‑]Live[-\d.]*|Gemini Helium|Gemini 4|Claude (?:Opus|Sonnet) 5\.6|Claude 5\.6(?: Sonnet)?|Mistral 5|INTELLECT-4|Intellect-4|EmbeddingGemma|Muse Realtime|Inkling|ParaTTT|Realtime STT|Sonnet and Opus|Helium|new models?|Releases') + r'|Kimi K3|Kimi 首款|Flash 模型|模型问鼎|大模型十大|Claude 5\.6|Opus 5\.6|GPT-Ada',
    'china': w(r'China|Chinas?|Chinese|Chine|chinesisch\w*|Shanghai|Beijing|DeepSeek|Kimi\w*|Qwen\w*|Alibaba|Tencent|Huawei') + r'|国产|中国|腾讯|阿里|豆包|火山引擎|百度|宇树|面壁|地平线|昇腾|可灵|WPS|微博|北大|南京大学|联想|星宸|智子芯元|AIVA|360成立|平安|华强方特|本末科技|蔚来|苏昊|刘知远',
}
RX = {k: re.compile(v, re.I if k not in ('eu', 'marketing') else 0) for k, v in REGELN.items()}
RANG = ['roboter', 'auto', 'medizin', 'recht', 'chips', 'marketing', 'sicherheit', 'forschung', 'medien', 'geld',
        'arbeit', 'bildung', 'modelle', 'opensource', 'agenten', 'eu', 'china']      # wer zuerst steht, wird Hauptthema

# ---------------------------------------------------------------- 媒体
NUR_KI = {'OpenAI', 'HuggingFace博客', 'DeepMind', 'Google AI', '微软AI', 'NVIDIA生成式AI', 'The Decoder', 'MarkTechPost',
          'TechCrunch-AI', 'ArsTechnica-AI', 'MIT科技评论AI', 'LatentSpace', 'TheVerge-AI', 'AWS-ML博客', '量子位',
          '机器之心(gnews桥)', '新智元(gnews桥)', 'GoogleResearch', 'AppleML研究', 'HFPapers', 'Claude Code Release'}
KI = re.compile(w(r'KI|AI|A\.I|AIs|IA|LLMs?|RSI|AEO|GEO|xAI|TOPS|AIGC|GPUs?|chips?|puces|robots?|Roboter\w*|robotics|agents?|agentic|prompts?|data cent(?:er|re)s?|autonomous|Halbleiter|Muses?|Autonome Testfahrten|Robotaxi\w*')
                + r'|KI-|-KI\b|OpenAI|Anthropic|Claude|GPT|Gemini|Nvidia|英伟达|黄仁勋|Jensen Huang|Mistral|K[üu]nstliche Intelligenz|intelligence artificielle|芯片|算力|Infineon|机器人|具身|宇树|Agentic|智能体|大模型|人工智能|Altman|奥特曼|Amodei|Copilot|DeepSeek|Kimi|Qwen|豆包|数据中心|自动驾驶|无人驾驶|Tesla|Pigment|Skydive|Codex|Seltene Erden|Exportkontroll|Boris Cherny|超级员工|全模态|本末科技', re.I)
with open(os.path.join(HIER, '来源.json'), encoding='utf-8') as _d:
    QUELLEN = json.load(_d)['quellen']
HAUS = {f: q['haus'] for q in QUELLEN for f in q['feeds']}
BRUECKE = {a: q['haus'] for q in QUELLEN for a in q.get('alias', ())}        # Google-News-Brücke: so steht das Haus hinten im Titel
WEG = re.compile(r'^(?:Anzeige|heise-Angebot)|ChainCatcher$|AI应用场景案例|InfoQ技术大会', re.I)


@dataclasses.dataclass
class Urteil:
    """当天答题里，会影响热度的三样。网址都先用 norm() 过一遍。"""
    ereignisse: dict = dataclasses.field(default_factory=dict)      # 事件名 -> [网址]
    korrektur: dict = dataclasses.field(default_factory=dict)       # 网址 -> [题材]
    keine_ki: set = dataclasses.field(default_factory=set)          # 网址


def saubere(t):
    return re.sub(r'^\[[^\]]+\]\s*', '', html.unescape(t)).strip()


def quelle(i):
    m = re.match(r'^\[([^\]]+)\]', i['title'])
    return m.group(1) if (i['src'] == '官方RSS' and m) else i['src']


def haus(i):
    """echter Name des Hauses; bei der Google-News-Brücke steht er hinten im Titel."""
    q = quelle(i)
    if 'gnews' in q:
        n = saubere(i['title']).rsplit(' - ', 1)[-1].strip()
        return BRUECKE.get(n, n)
    return HAUS.get(q, q)


def slug(u):
    return re.sub(r'[-_/]+', ' ', re.sub(r'^https?://[^/]+', '', html.unescape(u)).split('?')[0])


def zeit(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(UTC)


MIT_FRAGE = ('mp.weixin.qq.com', 'qwen.ai', 'news.ycombinator.com')       # 这几家把文章编号写在问号后面，去掉就全成了同一篇


def norm(u):
    u = html.unescape(u or '').strip()
    u = re.sub(r'^https?://(www\.)?', '', u).split('#')[0]
    if u.split('/')[0] not in MIT_FRAGE:
        u = u.split('?')[0]
    return re.sub(r'/{2,}', '/', u).rstrip('/')


def text(i):
    """Titel ohne Quellenkürzel; Golem verliert im alten Feed die Umlaute, dort hilft die Adresse mit."""
    t = saubere(i['title'])
    q = quelle(i)
    if 'gnews' in q:
        t = t.rsplit(' - ', 1)[0]
    if q == 'Golem':
        t += ' | ' + slug(i['url'])
    return t


def ist_ki(i, urteil):
    u = norm(i['url'])
    if WEG.search(saubere(i['title'])) or u in urteil.keine_ki:
        return False
    return u in urteil.korrektur or quelle(i) in NUR_KI or bool(KI.search(text(i)))


def themen_regel(i):
    """只按标题认，不看答题。最多三个。"""
    t = text(i)
    if quelle(i) == 'Claude Code Release':
        return ['agenten']
    treffer = [k for k in RANG if RX[k].search(t)]
    if quelle(i) == 'HFPapers' and 'forschung' not in treffer:
        treffer.insert(0, 'forschung')
    if not treffer and quelle(i) in ('SearchEngineJournal', 'Digiday', 'MarketingDive', 'ModernRetail', 'onlinemarketing.de', 'OMR'):
        return ['marketing']
    if quelle(i) == 'MarkTechPost' and re.search(r'\bReleases\b', t) and 'modelle' not in treffer:
        treffer.append('modelle')
    return treffer[:3]


def themen_von(i, urteil):
    fest = urteil.korrektur.get(norm(i['url']))
    return list(fest) if fest is not None else themen_regel(i)


# ---------------------------------------------------------------- Daten holen
def jetzt_aus(ledger):
    """das jüngste Datum, das der Abruf selbst hinterlassen hat"""
    return max(dt.datetime.fromisoformat(i['when'][:19]).replace(tzinfo=UTC) for i in ledger if i.get('when'))


def als_bericht(i, urteil):
    return {'zeit': zeit(i['pub']), 'haus': haus(i), 'titel': text(i), 'roh': i['title'], 'url': html.unescape(i['url']),
            'themen': themen_von(i, urteil), 'quelle': quelle(i), 'nur_tag': i['pub'][11:19] == '00:00:00'}


def berichte(ledger, jetzt, urteil):
    """alle KI-Berichte mit Zeitangabe bis jetzt; Google-News-Doppel desselben Hauses zählen einmal"""
    r, gesehen = [], set()
    for i in ledger:
        if not i.get('pub'):
            continue                                    # ohne Zeit zählt nichts
        z = zeit(i['pub'])
        if z > jetzt or not ist_ki(i, urteil):
            continue
        schl = (haus(i), text(i), z.astimezone(BERLIN).date())
        if schl in gesehen:
            continue
        gesehen.add(schl)
        r.append(als_bericht(i, urteil))
    return sorted(r, key=lambda x: x['zeit'], reverse=True)


LUECKE = dt.timedelta(hours=36)         # so lange darf zwischen zwei Abrufen nichts kommen, danach zählt die Reihe neu


def serie_ab(ledger):
    """Seit wann wird ohne größere Lücke abgerufen? Was davor eingesammelt wurde, sagt nichts darüber, wie weit ein Feed zurückreicht."""
    w = sorted({i['when'][:19] for i in ledger if i.get('when')}, reverse=True)
    ab = w[0]
    for a, b in zip(w, w[1:]):
        if dt.datetime.fromisoformat(a) - dt.datetime.fromisoformat(b) > LUECKE:
            break
        ab = b
    return ab


def baender(ledger):
    """Wie weit reicht jeder Feed im Ledger zurück? Nur die Abrufe der laufenden Reihe zählen (serie_ab).
    Ein Haus mit mehreren Feeds gilt erst ab dem Zeitpunkt als vollständig, ab dem alle seine Feeds da sind."""
    feed, ab = {}, serie_ab(ledger)
    for i in ledger:
        if (i.get('when') or '')[:19] < ab or not i.get('pub'):
            continue
        q, z = quelle(i), zeit(i['pub'])
        a = feed.setdefault(q, [z, z, 0, set()])
        a[0], a[1], a[2] = min(a[0], z), max(a[1], z), a[2] + 1
        a[3].add(haus(i))
    return feed


def vergleichskreis(feed, seit):
    """Häuser, deren sämtliche Feeds mindestens bis `seit` zurückreichen"""
    gut, schlecht = set(), set()
    for q, a in feed.items():
        (gut if a[0] <= seit else schlecht).update(a[3])
    return gut - schlecht


# ---------------------------------------------------------------- 1. Thema mal Tag, 2. rauf und runter
SPIEL = dt.timedelta(minutes=90)        # so viel darf einem Feed am Anfang des vorletzten Fensters fehlen
DUENN = 10                              # unter zehn Quellen sagt ein Prozentwert nichts


def tabelle(ber, feed, jetzt, tage=7):
    """Ein Tag ist ein Fenster von 24 Stunden; das letzte endet genau bei `jetzt`. Es zählt nur der Vergleichskreis."""
    kreis = vergleichskreis(feed, jetzt - dt.timedelta(hours=48) + SPIEL)
    fenster = [(jetzt - dt.timedelta(hours=24 * (n + 1)), jetzt - dt.timedelta(hours=24 * n)) for n in range(tage - 1, -1, -1)]
    aktiv = [set() for _ in fenster]
    je, zahl = collections.defaultdict(set), collections.Counter()
    for b in ber:
        if b['nur_tag'] or b['haus'] not in kreis:
            continue
        for n, (von, bis) in enumerate(fenster):
            if von < b['zeit'] <= bis:
                aktiv[n].add(b['haus'])
                for k in b['themen']:
                    je[(k, n)].add(b['haus'])
                    zahl[(k, n)] += 1
    kopf = [{'datum': bis.astimezone(BERLIN).date().isoformat(), 'von': iso(von), 'bis': iso(bis),
             'haeuser_mit_ki': len(aktiv[n]), 'duenn': len(aktiv[n]) < DUENN} for n, (von, bis) in enumerate(fenster)]
    reihen = []
    for k, name in THEMEN:
        t = [{'datum': kopf[n]['datum'], 'haeuser': len(je[(k, n)]), 'meldungen': zahl[(k, n)],
              'wert': round(100 * len(je[(k, n)]) / len(aktiv[n])) if aktiv[n] else 0} for n in range(tage)]
        reihen.append({'thema': k, 'name': name, 'tage': t, 'veraenderung': t[-1]['wert'] - t[-2]['wert']})
    return kopf, reihen, sorted(kreis)


def rauf_runter(reihen, n=3):
    """größte Zu- und Abnahme zwischen den letzten beiden Fenstern; unter drei Häusern ist es kein Thema, nur Zufall.
    An dünnen Tagen kommen keine drei zusammen, dann sind es weniger: was gefallen ist, steht nie unter „wird heißer“."""
    r = [x for x in reihen if max(x['tage'][-1]['haeuser'], x['tage'][-2]['haeuser']) >= 3]
    r.sort(key=lambda x: (x['veraenderung'], x['tage'][-1]['haeuser'] - x['tage'][-2]['haeuser']))
    return [x['thema'] for x in r[::-1] if x['veraenderung'] > 0][:n], [x['thema'] for x in r if x['veraenderung'] < 0][:n]


def iso(z):
    return z.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


# ---------------------------------------------------------------- 3. die heißesten Ereignisse
def ereignis_berichte(ber, urteil):
    """je Ereignis alle Berichte mit Uhrzeit, der jüngste zuerst. Welche Adressen zusammengehören, steht im Urteil des Tages."""
    je = collections.defaultdict(list)
    for b in ber:
        if not b['nur_tag']:
            je[norm(b['url'])].append(b)
    aus = {}
    for name, urls in urteil.ereignisse.items():
        treffer = [b for u in dict.fromkeys(map(norm, urls)) for b in je.get(u, ())]
        aus[name] = sorted(treffer, key=lambda b: b['zeit'], reverse=True)
    return aus


def je_haus(treffer):
    """jedes Haus nur einmal, mit seinem jüngsten Bericht"""
    aus = {}
    for b in sorted(treffer, key=lambda b: b['zeit'], reverse=True):
        aus.setdefault(b['haus'], b)
    return list(aus.values())


def hitzewert(treffer, wann):
    """10 Punkte je Haus, alle 24 Stunden die Hälfte; jedes Haus mit seinem jüngsten Bericht bis `wann`"""
    letzte = {}
    for b in treffer:
        if b['zeit'] <= wann and (b['haus'] not in letzte or b['zeit'] > letzte[b['haus']]):
            letzte[b['haus']] = b['zeit']
    return sum(10 * 0.5 ** ((wann - z).total_seconds() / 86400) for z in letzte.values())


def rangliste(ber, jetzt, urteil, n=10):
    alle = ereignis_berichte(ber, urteil)
    alle = {k: v for k, v in alle.items() if any(b['zeit'] > jetzt - dt.timedelta(hours=48) for b in v)}
    gestern = jetzt - dt.timedelta(hours=24)
    def rang(wann):
        folge = sorted(((round(hitzewert(v, wann), 4), k) for k, v in alle.items()), key=lambda x: (-x[0], x[1]))
        return {k: i + 1 for i, (h, k) in enumerate(folge) if h > 0}
    heute_r, gestern_r = rang(jetzt), rang(gestern)
    aus = []
    for k in sorted(heute_r, key=heute_r.get)[:n]:
        v = alle[k]
        kurve = [round(hitzewert(v, jetzt - dt.timedelta(hours=8 * m)), 1) for m in range(6, -1, -1)]
        erste = min(b['zeit'] for b in v)
        spitze = max(kurve)
        status = 'neu' if erste > gestern else ('kuehlt' if kurve[-1] <= 0.75 * spitze else 'heiss')
        aus.append({'id': k, 'rang': heute_r[k], 'rang_gestern': gestern_r.get(k),
                    'veraenderung': (gestern_r[k] - heute_r[k]) if k in gestern_r else None,
                    'wert': round(hitzewert(v, jetzt), 1), 'haeuser': len({b['haus'] for b in v}),
                    'verlauf': kurve, 'status': status, 'erster_bericht': iso(erste), 'berichte': v})
    return aus, heute_r


# ---------------------------------------------------------------- alles zusammen
def rechne(ledger, jetzt, urteil):
    ber, feed = berichte(ledger, jetzt, urteil), baender(ledger)
    kopf, reihen, kreis = tabelle(ber, feed, jetzt)
    rauf, runter = rauf_runter(reihen)
    top, raenge = rangliste(ber, jetzt, urteil)
    return {'jetzt': iso(jetzt), 'tage': kopf, 'themen': reihen, 'rauf': rauf, 'runter': runter, 'kreis': kreis, 'top10': top, 'raenge': raenge}
