#!/usr/bin/env python3
"""写出来的文字合不合格。答题时用它，出数据前的总检查也用它，所以两处说法不会打架。

只查机器查得准的：长短、标点、数字和引文有没有出处、三种语言说的数是不是一样。话顺不顺、意思对不对，得人看。
"""
import pathlib, re, sys

import 归组

HIER = pathlib.Path(__file__).resolve().parent

SPR = ('zh', 'de', 'en')
WIE = {'zh': '中文', 'de': '德语', 'en': '英语'}
WAS = {'titel': '标题', 'satz': '一句话', 'warum': '为什么'}
GRENZE = {'titel': {'zh': 30, 'de': 68, 'en': 72}, 'satz': {'zh': 56, 'de': 140, 'en': 135}, 'warum': {'zh': 62, 'de': 165, 'en': 155}}      # 中文标题数汉字，其余数字符
HAN = '[\u4e00-\u9fff]'
HEUTE = {'zh': '今天|昨天|今日|昨日|明天|刚刚|今早|今晚|昨晚', 'de': r'\b(?:heute|gestern|morgen|soeben|gerade eben)\b', 'en': r'\b(?:today|yesterday|tomorrow|tonight|just now)\b'}
KEIN_ZITAT = {'new york times', '技能', '模型福利'}                          # 加了引号但不是引文：报名、译出来的行话


def __getattr__(name):
    """B：每日备稿的脚本，借它查数字和专名。用到才装：每小时并标题那一步跑在公开仓，那边没有它，也用不着。"""
    if name != 'B':
        raise AttributeError(name)
    for p in (HIER.parent / '每日备稿', HIER.parent / '引擎'):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import 备稿
    globals()['B'] = 备稿
    return 备稿


def _b():
    return globals().get('B') or __getattr__('B')


# 报纸、杂志、电视新闻，三种语言都写原名：（中文里见过的译名，说明是哪国的，原名）
PRESSE = [('法兰克福汇报', '', 'FAZ'), ('世界报(?!道)', '', 'Le Monde'), ('(?:德国)?《商报》|德国商报', '德国 ', 'Handelsblatt'), ('德国《?时代周报', '德国 ', 'Die Zeit'),
          ('明镜周刊|《明镜(?=》)', '', 'Der Spiegel'), ('南德意志报', '', 'Süddeutsche Zeitung'), ('德国《?经济周刊', '德国 ', 'WirtschaftsWoche'), ('经理人杂志', '', 'manager magazin'),
          ('德国电视一台《?每日新闻', '德国电视新闻 ', 'tagesschau'), ('奥地利《?标准报(?!告)', '奥地利 ', 'Der Standard'), ('新苏黎世报', '', 'NZZ'), ('西班牙《?国家报(?!告)', '西班牙 ', 'El País'),
          ('费加罗报', '', 'Le Figaro'), ('回声报', '', 'Les Echos'), ('金融时报', '', 'Financial Times'), ('(?<!保)卫报(?!告)', '', 'The Guardian'), ('纽约时报', '', 'New York Times'),
          ('华盛顿邮报', '', 'Washington Post'), ('华尔街日报', '', 'Wall Street Journal'), ('麻省理工科技评论', '', 'MIT Technology Review')]


def presse(t):
    """中文里的报名换成原名：法国《世界报》说 → 法国 Le Monde 说。挨着汉字、字母、数字空一格，挨着标点不空。"""
    for rx, land, name in PRESSE:
        t = re.sub(rf'(?P<v>[\u4e00-\u9fffA-Za-z0-9])?(?P<n>《?(?:{rx})》?)(?=(?P<h>[\u4e00-\u9fffA-Za-z0-9])?)',
                   lambda m: name if m['n'] == m.string else (m['v'] or '') + (' ' if m['v'] and not land else '') + land + name + (' ' if m['h'] else ''), t)
    return t


def presse_alles(x):
    """整包材料（昨天的账、备稿的卡）里的中文，报名都换成原名。"""
    if isinstance(x, dict):
        return {k: presse(v) if k.endswith('zh') and isinstance(v, str) else presse_alles(v) for k, v in x.items()}
    return [presse_alles(v) for v in x] if isinstance(x, list) else x


def laenge(feld, s, t):
    return len(re.findall(HAN, t)) if (feld, s) == ('titel', 'zh') else len(t)


def form(t, s):
    """一段文字的写法问题。"""
    bad = []
    if '…' in t or '...' in t:
        bad.append('有省略号')
    if t != t.strip() or '  ' in t:
        bad.append('空格不对')
    if '"' in t:
        bad.append('用了直引号')
    if re.search(r'lorem|todo|xxx|platzhalter|占位', t, re.I):
        bad.append('像占位文字')
    if re.search('[\U0001F000-\U0001FAFF\u2600-\u27BF]', t):
        bad.append('有表情符号')
    if s == 'zh':
        bad += [f'报名写原名 {name}' for rx, _, name in PRESSE if re.search(rx, t)]
    if s != 'zh' and re.search(HAN + '|[，。：；！？「」《》]', t):
        bad.append('混进了中文')
    if s == 'de' and re.search('[“”]', re.sub('„[^“”]*“', '', t)):
        bad.append('德语引号要写成 „…“')
    if s == 'en' and '„' in t:
        bad.append('英语引号要写成 “…”')
    if s != 'zh' and re.search(r'\bSie\b(?= (?:können|sollten|müssen|haben|werden))', t):
        bad.append('德语用 du，不用 Sie')
    return bad


def glatt(t):
    return re.sub(r'\s+', ' ', re.sub('[„“”«»「」]', '', t.replace('’', "'").replace('‘', "'"))).lower().strip(' .,!')


def zitate(t, s):
    return [z for z in re.findall('„([^“]+)“' if s == 'de' else '“([^”]+)”', t) if glatt(z) not in KEIN_ZITAT]


def zahlen_fremd(t, quelle):
    """t 里哪些数字在 quelle 里找不到。"""
    return _b().unsupported_numbers(t, quelle)


def _alias(w):
    return {x for x in 归组.beutel(w) if x[0] == '#'}



def namen_fremd(t, quelle, erlaubt=()):
    """中文里夹的外文名，原文里要有。原文写「奥特曼」、我们写 Altman 也算有。"""
    B = _b()
    da, ok = {x for x in 归组.beutel(quelle) if x[0] == '#'}, {B._norm(x) for n in erlaubt for x in [n, *n.split()]}
    return [w for w in B.unknown_names(t, quelle) if B._norm(w) not in ok and not (_alias(w) and _alias(w) <= da)]


MODELLNUMMER = re.compile(r'\b(?!(?:Von|Bis|Auf|Um|Über|Rund|Fast|Nur|Mit|From|To|At|Up|Over|About|Only|Nearly|With)\b)[A-Z][\w-]*[ \-‑]?\d+\.\d{1,2}(?!\d)(?! ?(?:%|Prozent|per ?cent|Mrd|Mio|Milli|billion|million|TOPS))')      # 产品名加版本号：一种语言写了，另一种只说「新版」，不算说错数
JAHR_WORT = {'zh': '去年|今年|明年|前年|年初|年底', 'de': r'Vorjahr|(?:letzte|vergangene|vorige|diese|nächste|kommende)[nsm]* Jahr|Jahres(?:anfang|ende|beginn)', 'en': r'(?:last|this|next|previous) year|year (?:earlier|before|ago)|year’s'}


def dreimal(texte, woher=''):
    """三种语言说的数字是不是一样。texte 是 {zh,de,en}。型号不比；一种写 2025、另一种写「去年」也算一样。"""
    bad = []
    nackt = {s: MODELLNUMMER.sub(' ', texte[s]) for s in SPR}
    for a, b in (('zh', 'de'), ('de', 'zh'), ('en', 'de'), ('de', 'en')):
        fremd = [x for x in _b().unsupported_numbers(nackt[a], nackt[b]) if not (re.fullmatch(r'(?:19|20)\d\d', x) and re.search(JAHR_WORT[b], texte[b], re.I))]
        if fremd:
            bad.append(f"{woher}{WIE[a]}里的 {'、'.join(fremd)}，{WIE[b]}里没有")
    return bad


def text(feld, texte, quelle, erlaubt=(), geprueft=()):
    """一条新闻里的一栏（titel / satz / warum），三种语言一起查。返回问题列表，空的就是合格。
    erlaubt：来源自己的名字，不用在原文里找。geprueft：答题的人写了「认 …」、说自己核过的词和数字。"""
    bad, leer = [], [s for s in SPR if not texte.get(s)]
    if leer:
        return [] if len(leer) == 3 and feld == 'warum' else [f"{WAS[feld]}缺{'、'.join(WIE[s] for s in leer)}"]
    quelle += '\n' + ' '.join(geprueft)
    glatte_quelle = glatt(quelle)
    for s in SPR:
        t, w = texte[s], f'{WIE[s]}{WAS[feld]}'
        n = laenge(feld, s, t)
        if n > GRENZE[feld][s]:
            bad.append(f"{w} {n} {'字' if s == 'zh' else '个字符'}，最多 {GRENZE[feld][s]}")
        bad += [f'{w}：{x}' for x in form(t, s)]
        bad += [f'{w}的数字 {x} 在原文里找不到' for x in zahlen_fremd(t, quelle)]
        bad += [f'{w}加了引号的「{z}」不是原话' for z in zitate(t, s) if len(z) > 3 and glatt(z) not in glatte_quelle]
        if feld == 'titel' and t.endswith(('.', '。')):
            bad.append(f'{w}末尾不用句号')
    bad += [f'中文{WAS[feld]}里的 {x} 在原文里找不到' for x in namen_fremd(texte['zh'], quelle, erlaubt)]
    return bad + ([] if any('数字' in x for x in bad) else [x for x in dreimal(texte, WAS[feld] + '：') if not any(g in x for g in geprueft)])


def relativ(texte):
    """文字里有没有「今天、昨天」：当天能用，隔天再用就错了。"""
    return any(re.search(HEUTE[s], texte[f][s], re.I) for f in WAS for s in SPR if texte.get(f))


# ---------------------------------------------------------------- 三句话和热度的校验
def satzfehler(x):
    """「三句话」里一句的长短和写法。"""
    n = len(re.findall(HAN, x['zh'])) + len(re.findall(r'[A-Za-z0-9]+', x['zh']))
    bad = [f'中文 {n} 个字，最多 24'] if n > 24 else []
    bad += [f"{WIE[s]} {len(x[s].split())} 个词，最多 {m}" for s, m in (('de', 16), ('en', 18)) if len(x[s].split()) > m]
    return bad + [f'{WIE[s]}：{y}' for s in SPR for y in form(x[s], s)]


GRUND_MAX = {'升': dict(zh=50, de=120, en=115), '降': dict(zh=50, de=130, en=132)}                                     # 升的原因排在首屏一行四栏里，长了会把四条要闻顶出屏幕


def grundfehler(x, art):
    """升降原因的长短。"""
    return [f"{WIE[s]} {len(x[s])} 个{'字' if s == 'zh' else '字符'}，最多 {m}" for s, m in GRUND_MAX[art].items() if len(x[s]) > m]


_WORTZAHL = {'zh': dict(zip('一两二三四五六七八九十', (1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10))),
             'de': dict(zip('ein eine einer einem einen eins beide beiden erste ersten zweite zweiten dritte dritten zwei drei vier fünf sechs sieben acht neun zehn elf zwölf'.split(), (1, 1, 1, 1, 1, 1, 2, 2, 1, 1, 2, 2, 3, 3, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12))),
             'en': dict(zip('one both first second third two three four five six seven eight nine ten eleven twelve'.split(), (1, 2, 1, 2, 3, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)))}
_HAUS = {'de': r'(?:dieser |der )?(?:Quellen?|Medien|Medium|Redaktion(?:en)?|H(?:ä|ae)user)', 'en': r'(?:of (?:these|the) )?(?:sources?|outlets?|newsrooms?)'}
_ZH_ZAHL = '二?十[一二三四五六七八九]?|[一两二三四五六七八九]'


def _zh(w):
    a, _, b = w.partition('十')
    return (_WORTZAHL['zh'].get(a, 1) * 10 + _WORTZAHL['zh'].get(b, 0)) if '十' in w else _WORTZAHL['zh'][w]


def hitzezahlen(t, s):
    """一句热度总结里明说的数：阿拉伯数字、写成字的家数（三家、drei Quellen）、第几名。"""
    z = {int(x) for x in re.findall(r'\d+', t)}
    if s == 'zh':
        return z | {_zh(x) for x in re.findall(f'(?<![十百几])({_ZH_ZAHL})家(?!公司|企业|厂|[也都]没)|第({_ZH_ZAHL})(?![十百])', t) for x in x if x}
    wort = '|'.join(_WORTZAHL[s])
    muster = r'\b(' + wort + r')\b(?: (?!(?:and|und|of|der|dieser|' + wort + r')\b)[\w-]+){0,2}? ' + _HAUS[s] + r'\b' + (r'|\bnumber (\w+)' if s == 'en' else r'|\bPlatz (\w+)')
    return z | {_WORTZAHL[s][x.lower()] for x in re.findall(muster, t, re.I) for x in x if x.lower() in _WORTZAHL[s]}


def alle_zahlwoerter(t, s):
    """放宽了找：凡是能当成数的都算。用来比三种语言，免得「第二」和 Platz 2 对不上。"""
    z = {int(x) for x in re.findall(r'\d+', t)}
    if s == 'zh':
        return z | {_zh(x) for x in re.findall(_ZH_ZAHL, t)}
    return z | {_WORTZAHL[s][x.lower()] for x in re.findall(r'\w+', t) if x.lower() in _WORTZAHL[s]}


def _ohne_beleg(t, quelle):
    """t 里哪些阿拉伯数字在 quelle 里找不到。100 亿和 zehn Milliarden 算同一个数。"""
    return {int(n) for w in _b().unsupported_numbers(t, quelle) for n in re.findall(r'\d+', w)}


def zahlfehler(x, erlaubt, stoff=None):
    """x：{zh,de,en}。每个数都要在表里，或者依据的那条新闻里就写着（stoff：那些新闻的文字，三种语言各一段）；三种语言说的数要一样。"""
    z = {s: hitzezahlen(x[s], s) for s in SPR}
    fremd = {s: (z[s] - erlaubt) & (_ohne_beleg(x[s], stoff[s]) if stoff else z[s]) for s in SPR}
    bad = [f"{WIE[s]}里的 {'、'.join(map(str, sorted(fremd[s])))} 不在表里，依据的新闻里也没写" for s in SPR if fremd[s]]
    for a, b in (('zh', 'de'), ('de', 'zh'), ('en', 'de'), ('de', 'en')):
        fremd = z[a] - alle_zahlwoerter(x[b], b)
        if fremd - erlaubt:
            fremd &= erlaubt | _ohne_beleg(x[a], x[b])
        if fremd:
            bad.append(f"{WIE[a]}里说了 {'、'.join(map(str, sorted(fremd)))}，{WIE[b]}里没说")
    return bad + [f'{WIE[s]}：{y}' for s in SPR for y in form(x[s], s)]


def worte(ms):
    """几条新闻的文字，三种语言各一段。"""
    ms = list(ms)
    return {s: ' '.join(m[f][s] for m in ms for f in WAS if m.get(f)) for s in SPR}


def zahlen_erlaubt(hitze, worum):
    """一句话里能写的数：它说的那几个题材、那几件事，加上两天的总数、几家参加对比和 24 小时这类。"""
    t = {x['thema']: x for x in hitze['themen']}
    z = {24, 48, 7, 10, 3, len(hitze['kreis']), hitze['tage'][-1]['haeuser_mit_ki'], hitze['tage'][-2]['haeuser_mit_ki']}
    for w in worum:
        if w in t:
            x, y = t[w]['tage'][-1], t[w]['tage'][-2]
            z |= {x['haeuser'], y['haeuser'], x['wert'], y['wert'], abs(t[w]['veraenderung'])}
        for e in hitze['top10']:
            if e['id'] == w:
                z |= {e['rang'], e['haeuser']} | ({e['rang_gestern'], abs(e['veraenderung'])} if e['rang_gestern'] else set())
    return z


# 占比 0% 的题材，页面上不显示，读者找不到它。总结里也就不提；说「写它的一家也没有」，也是在提
_KEINER = {'zh': r'一家(?:媒体|来源|报纸)?(?:都|也)?没|没有(?:一家|来源|媒体|报纸)|没人(?:再|在)?[写报提]|零家|(?<!\d)0 ?家|(?<!\d)0%',
           'de': r'\bkeine?[rsmn]? (?:einzige[rsn]? )?(?:der |dieser )?(?:Quellen?|Medi(?:en|um)|Redaktion(?:en)?|Zeitung(?:en)?|Blatt)\b|\bkeine?[rsmn]? mehr (?:über|zu|von|zum|zur)\b|\bniemand(?: mehr)? (?:schr|über|bericht)|(?:schreibt|schrieb|berichte\w*) (?:\w+ ){0,3}niemand\b|\bnull (?:Quellen|Medien|Prozent)|(?<!\d)0 (?:von|Quellen|Medien|%)',
           'en': r'\bnone\b|\bno (?:sources?|outlets?|newsrooms?|papers?)\b|\b(?:no one|nobody) (?:\w+ )?(?:wrote|writes|write|writing|covered|covers|covering|report\w*)\b|\bnot (?:one|a single) (?:source|outlet|newsroom|paper)|\bzero (?:sources|outlets|percent)|(?<!\d)0 (?:of|sources|outlets|percent)|(?<!\d)0%'}


def nullfehler(x, hitze, namen, worum=()):
    """一句总结里有没有提到今天占比 0% 的题材。namen：题材 → 三种语言的名字；worum：答题时写明这句说的是谁。"""
    bad = [f"{WIE[s]}「{m[0]}」" for s in SPR for m in [re.search(_KEINER[s], x[s], 0 if s == 'zh' else re.I)] if m]
    for k in [t['thema'] for t in hitze['themen'] if not t['tage'][-1]['wert']]:
        teile = {s: namen[k][s].split('与' if s == 'zh' else ' & ') for s in SPR}
        trifft = sum(any(w in x[s] if s == 'zh' else re.search(rf'\b{re.escape(w)}\b', x[s]) for w in teile[s]) for s in SPR)
        if k in worum or trifft > 1:                                                                     # 只有一种语言里碰巧撞上（德语的 Medien 也指媒体）不算
            bad.append(f"「{namen[k]['zh']}」今天是 0%")
    return [f"提到了今天一家都没写的题材（{'、'.join(bad)}）。占比 0% 的，页面上不显示，总结里也别提，换一件今天有人写的事"] if bad else []
