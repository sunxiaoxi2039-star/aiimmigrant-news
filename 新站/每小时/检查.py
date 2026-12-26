#!/usr/bin/env python3
"""检查一整包数据，哪一天的都行。全过才算出成。

    python3 日更.py 检查                查最近一天
    python3 日更.py 检查 --包 目录       查任何一个装着 daten.json、daten.js、记账.json 的目录

每个数都从原料重新算一遍，不信 daten.json 自己写的。原料三样：抓取台账、来源给的摘要、当天的记账（哪些报道是同一件事、哪些题材改过）。
并进了每小时欧洲标题的包也能查：多一样原料 live.json。

查不了的：译文准不准、话说得顺不顺。那得人对着原文看。
"""
import sys
sys.dont_write_bytecode = True
import codecs, datetime as dt, functools, html, itertools, json, pathlib, re

import 规矩 as R
import 拼装 as P, 热度 as H
SPR, HAN = R.SPR, R.HAN
HIER = pathlib.Path(__file__).resolve().parent
TAG = dt.timedelta(hours=24)


class Stoff:
    """查一包数据要用的原料。摘要、昨天的记账、站点仓库可以没有：没有就少查那几处，并且说出来。"""

    def __init__(self, D, ledger, konto, auszug=None, gestern=None, live=None, repo=None, js=None):
        self.D, self.ledger, self.konto, self.live, self.repo, self.js = D, ledger, konto, live, repo and pathlib.Path(repo), js
        self.auszug, self.hinweise = auszug, []
        self.gestern = (gestern or {}).get('geschichten', {})
        self.geprueft = (konto or {}).get('geprueft', {})
        self.woanders, self.nachgelesen = False, set((konto or {}).get('nachgelesen', []))      # 答题的人打开原文读到的句子只留在他那台机器上
        self.abgelaufen = set((konto or {}).get('geschichten', {})) if live else set()
        self.jetzt = H.zeit(D['jetzt']['zeit_utc'])
        self.stand = H.zeit(D['hitze']['tage'][-1]['bis_utc'])                 # 热度算到几点。并进了新标题的包，「现在」比它晚
        if konto:
            self.urteil = H.Urteil(konto['ereignisse'], {u: k for u, k in konto['korrektur'].items() if u not in set(konto['nur_paket'])}, set(konto['keine_ki']))
        self.roh = {}
        for i in ledger or ():
            self.roh.setdefault(H.norm(i['url']), []).append(i)
        for x in (konto or {}).get('extern', []):                                    # 抓取里没有、人打开核对过的
            self.roh.setdefault(H.norm(x['url']), []).append({'title': f"[{x['quelle']}] {x['originaltitel']}", 'url': x['url'], 'pub': x.get('zeit') or '', 'src': '官方RSS'})
        for e in (live or {}).get('items', []):
            P.quelle_live(e)                                                 # 来源表里没有的那家，先记上
            self.roh.setdefault(H.norm(e['url']), []).append({'title': e['title'], 'url': e['url'], 'pub': e['published_utc'], 'src': '每小时', 'haus': e['source']['name']})
        h, e, t = D['heute'], D['europa'], D['hitze']['top10']
        self.listen = {'heute': [h['aufmacher']] + h['wichtig'] + h['zeitleiste'], 'europa': e['meldungen'], 'top10': [x['meldung'] for x in t]}
        self.alle = {}
        for l in self.listen.values():
            for m in l:
                self.alle.setdefault(m['id'], m)
        self.eigene = [m for m in self.alle.values() if not m.get('nur_original')]      # 我们写过的；其余是每小时进来的原文标题

    @functools.cached_property
    def rechnung(self):
        return H.rechne(self.ledger, self.stand, self.urteil)

    def rohtext(self, u, auszug=True):
        k = H.norm(u)
        return ' \n '.join([html.unescape(i['title']) for i in self.roh.get(k, [])] + ([self.auszug[k]] if auszug and self.auszug and self.auszug.get(k) else []))

    def adressen(self, m):
        l = [(b['url'], b['quelle']) for b in m['berichte'] + m['stuetzen']]
        l += [(m[k]['url'], m[k]['quelle']) for k in ('original', 'zitat') if m[k]]
        return l

    def quelltext(self, m):
        """一条新闻的全部原文，再加各篇的发布日期：日期写进文字里不算没出处。同一件事里同一家更早的那篇也算。"""
        us = {H.norm(u) for u, _ in self.adressen(m)} | set(self.konto['geschichten'].get(m['id'], {}).get('urls', []))
        tage = {H.zeit(b['zeit_utc']).astimezone(H.BERLIN) for b in m['berichte']} | {self.stand.astimezone(H.BERLIN)}
        return '\n'.join([self.rohtext(u) for u in sorted(us)] + [x['originaltitel'] for x in m['stuetzen']] + [f"{z.day}. {P.MONATE['de'][z.month - 1]} {z.year}" for z in tage])

    def unveraendert(self, m):
        """文字和昨天一字不差：昨天查过了。今天没有当时那份摘要，不拿它说事。"""
        a = self.gestern.get(m['id'])
        return bool(a) and all(a[f] == m[f] for f in R.WAS)


def rot(s):
    return codecs.decode(s, 'rot13')                                          # 名字在这里打乱了写，免得这个文件里也出现


MODELLE = '|'.join(rot(x) for x in ('pynhqr', 'pungtcg', 'tcg', 'trzvav', 'bchf', 'fbaarg', 'unvxh', 'pbqrk', 'zvfgeny', 'yynzn', 'qrrcfrrx', 'djra', 'xvzv', 'tebx', 'pbcvybg')) + '|' + bytes.fromhex('e8b186e58c85').decode()
try:
    from 不能写的名字 import VERBOTEN                                             # 只在引擎仓有。公开仓的 新站/每小时/ 里没有它：名单本身就不该公开
except ImportError:
    VERBOTEN = None
PRUEFUNGEN = []


def pruefe(name, roh=False):
    """roh：要拿抓取台账来对的。每小时并标题那一步手边没有台账，只跑不要它的那些。"""
    def merken(f):
        PRUEFUNGEN.append((name, f, roh))
        return f
    return merken


def texte(knoten, pfad=''):
    """所有三语文字，连同它在哪儿"""
    if isinstance(knoten, dict):
        if set(knoten) & set(SPR) and all(isinstance(v, str) for k, v in knoten.items() if k in SPR):
            yield pfad, knoten
            return
        for k, v in knoten.items():
            yield from texte(v, f'{pfad}.{k}' if pfad else k)
    elif isinstance(knoten, list):
        for n, v in enumerate(knoten):
            yield from texte(v, f'{pfad}[{n}]')


def fremde_sprache(s, pfad):
    """每小时进来的标题：三种语言都放原文，所以「混进中文」这类检查不管它。"""
    return pfad.startswith('europa.meldungen[') and s.D['europa']['meldungen'][int(re.search(r'\[(\d+)\]', pfad)[1])].get('nur_original')


# ================================================================ 字段
SCHABLONE = P.lies('字段.json')
MELDUNG = re.compile(r'^(?:heute\.(?:aufmacher|wichtig\[\]|zeitleiste\[\])|europa\.meldungen\[\]|hitze\.top10\[\]\.meldung)(?=$|\.)')
OHNE = ('ui', 'links', 'meins')                                               # 这几块不随日子变，直接和 固定.json 比


def form_von(knoten, pfad='', aus=None):
    """每个位置有哪些字段、是什么类型。一条新闻不管出现在哪一页，都记在 MELDUNG 底下。"""
    aus = {} if aus is None else aus
    pfad = MELDUNG.sub('MELDUNG', pfad)
    e = aus.setdefault(pfad or '.', {'typ': set(), 'felder': None, 'mal': set()})
    e['typ'].add({dict: 'objekt', list: 'liste', str: 'text', bool: 'ja/nein', int: 'zahl', float: 'zahl', type(None): 'leer'}[type(knoten)])
    if isinstance(knoten, dict):
        e['felder'] = set(knoten) if e['felder'] is None else e['felder'] & set(knoten)
        e['mal'] |= set(knoten)
        for k, v in knoten.items():
            if pfad or k not in OHNE:
                form_von(v, f'{pfad}.{k}' if pfad else k, aus)
    elif isinstance(knoten, list):
        for v in knoten:
            form_von(v, pfad + '[]', aus)
    return aus


def geruest(k):
    """只留骨架：字段名和类型，不看内容。"""
    return {x: geruest(v) for x, v in k.items()} if isinstance(k, dict) else [geruest(v) for v in k[:1]] if isinstance(k, list) else type(k).__name__


@pruefe('字段和定死的那份一个不差：不多、不少、类型一样')
def _(s):
    f, da = [], form_von(s.D)
    extra = {'.': {'live'}, 'MELDUNG': {'nur_original'}}
    for p, e in da.items():
        soll = SCHABLONE.get(p)
        if soll is None:
            if p not in ('live', 'MELDUNG.nur_original'):
                f.append(f'多出来的字段：{p}')
            continue
        if e['typ'] - set(soll['typ']):
            f.append(f"{p} 的类型是 {'/'.join(sorted(e['typ']))}，应是 {'/'.join(soll['typ'])}")
        if e['felder'] is not None and 'felder' in soll:
            fehlt, zuviel = set(soll['felder']) - e['felder'], e['mal'] - set(soll['felder']) - extra.get(p, set())
            if fehlt or zuviel:
                f.append(f"{p}：少 {'、'.join(sorted(fehlt)) or '无'}，多 {'、'.join(sorted(zuviel)) or '无'}")
    ui = {**s.D['ui'], 'europa': {**s.D['ui']['europa'], 'vorspann': P.FEST['ui']['europa']['vorspann']}}
    for name, ist, soll in (('ui', ui, P.FEST['ui']), ('links', s.D['links'], P.FEST['links']), ('meins', {k: s.D['meins'].get(k) for k in P.FEST['meins']}, P.FEST['meins'])):
        if ist != soll:
            f.append(f'{name} 和 固定.json 不一样')
    if geruest(s.D['meins']['karten']) != geruest(P.lies('卡片.json')['karten']) or set(s.D['meins']) != set(P.FEST['meins']) | {'themen', 'karten'}:
        f.append('meins 的字段不对')
    if s.D.get('live', True) is not True:
        f.append('live 只能是 true，预览用的干脆不带')
    if not isinstance(s.js, str):
        f.append('没有 daten.js')
    elif not (s.js.startswith('window.DATEN = ') and s.js.rstrip().endswith(';')) or json.loads(s.js[len('window.DATEN = '):].rstrip()[:-1]) != s.D:
        f.append('daten.js 和 daten.json 内容不一样')
    return len(da), f


@pruefe('配图：谁拍的、出处网址、许可、三语图注都有，图放在自己网站里；一手的标记对得上来源')
def _(s):
    f, n = [], 0
    for m in s.alle.values():
        n += 1
        b = m['foto']
        if b:
            g, z = b['图'], b['许可']
            if not re.fullmatch(r'bild/[a-z0-9][a-z0-9-]*\.(?:jpg|webp|avif|png)', g['文件']):
                f.append(f"{m['id']} 的图要放在自己网站的 bild/ 里，不许连到别人的网站：{g['文件'][:60]}")
            if not re.match(r'https://[^\s/]+', g['图的页面']) or z['网址'] and not z['网址'].startswith('https://'):
                f.append(f"{m['id']} 配图的出处或许可网址不对")
            f += [f"{m['id']} 配图没写{k}" for k in ('图注', '图注_de', '图注_en', '谁拍的或谁做的') if not (g[k] or '').strip()] + [f"{m['id']} 配图的出处小字缺 {s}" for s in SPR if not b['出处小字'][s].strip()]
            if b['放心程度'] not in ('放心', '基本放心', '当引用用') or b['放心程度'] == '放心' and not z['许可'].strip():
                f.append(f"{m['id']} 配图没写许可")
        soll = bool(m['original']) or any(P.quelle(x['quelle']).get('art') in ('firma', 'amt') for x in m['berichte'] if x['quelle'] in P.JE_HAUS)
        if m['erste_hand'] != soll:
            f.append(f"{m['id']} 的「一手」标错了")
    if s.D['erste_hand_adressen'] != P.erste_hand_adressen():
        f.append('erste_hand_adressen 和来源表不一样')
    return n, f


@pruefe('扫了几条、留了几条：从台账和记账里重新数一遍', roh=True)
def _(s):
    z, f = s.D['heute']['gezaehlt'], []
    if z != s.konto.get('gezaehlt'):
        f.append('和记账里的不一样')
    if z['behalten'] != s.D['heute']['anzahl']:
        f.append(f"留了 {z['behalten']} 条，「今天」那一栏是 {s.D['heute']['anzahl']} 条")
    von, bis = H.zeit(z['von_utc']), H.zeit(z['bis_utc'])
    n = len({H.norm(i['url']) for i in s.ledger if i.get('pub') and von < H.zeit(i['pub']) <= bis})
    if n != z['gelesen'] or bis != s.stand or von not in (P.tagesanfang(bis), bis - TAG):
        f.append(f"扫了 {z['gelesen']} 条，台账里数出来是 {n} 条")
    return 2, f


@pruefe('报错的收件地址：上线的那份不能还是占位的')
def _(s):
    a = s.D['links']['fehler_post']
    f = [] if re.fullmatch(r'[^@\s]+@[^@\s]+\.[a-z]+', a) else [f'不像一个地址：{a}']
    if s.D.get('live') and a.endswith(('@example.org', '@example.com', '.invalid')):
        s.hinweise.append('报错的收件地址还是占位的（固定.json 的 links.fehler_post）：读者能复制内容，邮件寄不到')
    return 1, f


# ================================================================ 文字
@pruefe('每段文字中、德、英都有；「为什么值得看」要么三语都有，要么都空')
def _(s):
    f, n = [], 0
    for p, t in texte(s.D):
        n += 1
        soll = {'zh', 'en'} if p.endswith('.bildidee') else set(SPR)
        if set(t) & set(SPR) != soll:
            f.append(f'{p} 语言不齐 {sorted(t)}')
            continue
        leer = [x for x in soll if not t[x]]
        if leer and not (p.endswith('.warum') and len(leer) == 3) and not (p.endswith('.satz') and len(leer) == 3 and fremde_sprache(s, p)):
            f.append(f'{p} 空着 {leer}')
    return n, f


@pruefe('没有省略号、占位文字、直引号、多余空格；德语英语里没有混进中文')
def _(s):
    f, n = [], 0
    for p, t in texte(s.D):
        if fremde_sprache(s, p) and p.endswith('.titel'):
            continue
        for x in SPR:
            if x in t:
                n += 1
                f += [f'{p}.{x} {y}：{t[x][:60]}' for y in R.form(t[x], x) if not (y == '空格不对' and p.endswith('trenner')) and not (y == '混进了中文' and (p == 'ui.kopf.sprache_zh' or p.endswith('.foto.出处小字')))]     # 作者的名字照原样写，日文、中文名都不翻
    return n, f


@pruefe('标题、一句话、为什么：长短、数字、引文、中文里的外文名，都对得上原文，三种语言说的数一样', roh=True)
def _(s):
    f, n, ohne = [], 0, 0
    namen = [v for q in H.QUELLEN for v in q['name'].values()]
    for m in s.eigene:
        if s.unveraendert(m):
            ohne += 1
            continue
        n += 3
        if s.auszug is None and m['grundlage'] == 'auszug' or s.woanders and m['id'] in s.nachgelesen:
            ohne += 1
            continue
        q = s.quelltext(m)
        for feld in R.WAS:
            f += [f"{m['id']} {x}" for x in R.text(feld, m[feld], q, namen, s.geprueft.get(m['id'], ()))]
    s.hinweise += [f"{i}：{'、'.join(w)} 在原文里找不到，答题的人说核过了" for i, w in s.geprueft.items() if i in s.alle]
    if ohne:
        s.hinweise.append(f"{ohne} 条的文字没有重核：" + ('这台机器上没有当天读过的原文' if s.auszug is None or s.woanders else '昨天写的、一字没改，昨天查过'))
    return n or 1, f


@pruefe('原话一字不差，译成读者那种语言时照抄原话', roh=True)
def _(s):
    f, n = [], 1
    for m in s.eigene:
        q = m['zitat']
        if not q:
            continue
        n += 1
        if q['sprache'] in SPR and q['uebersetzung'][q['sprache']] != q['text']:
            f.append(f"{m['id']} 原话那种语言被改写了")
        if q['text'] not in s.rohtext(q['url']) and not s.unveraendert(m) and s.auszug is not None and not (s.woanders and m['id'] in s.nachgelesen):
            f.append(f"{m['id']} 原话对不上：{q['text']}")
    return n, f


@pruefe('三句话：正好三句，中文不超过 24 个字，德语不超过 16 个词，都点得到新闻')
def _(s):
    sa, da = s.D['heute']['saetze'], {m['id'] for m in s.listen['heute']}
    f = [f'有 {len(sa)} 句'] if len(sa) != 3 else []
    for x in sa:
        f += [f"{y}：{x['zh']}" for y in R.satzfehler(x)] + ([] if x['meldung'] in da else [f"今天没有这条新闻：{x['meldung']}"])
    return len(sa), f


@pruefe('文字里说的星期几、同一天、前一天，和那篇报道的日期对得上', roh=True)
def _(s):
    f, n = [], 1
    GLEICH = {'zh': '同一天', 'de': 'am selben Tag', 'en': 'the same day'}
    VORTAG = {'zh': '前一天', 'de': 'ags zuvor|am Tag zuvor', 'en': 'a day earlier'}
    tag = lambda u: [H.zeit(i['pub']).astimezone(H.BERLIN).date() for i in s.roh.get(H.norm(u), []) if i.get('pub')]
    for m in s.eigene:
        if s.unveraendert(m):
            continue
        eigen, gesagt = dt.date.fromisoformat(m['datum']), {}
        andere = [d for b in m['berichte'][1:] + m['stuetzen'] for d in tag(b['url'])]
        quelle = s.quelltext(m)
        for x in SPR:
            t = ' '.join(m[feld][x] for feld in R.WAS)
            gesagt[x] = {i for i, w in enumerate(P.TAGE[x]) if w in t}
            n += len(gesagt[x])
            in_quelle = {i for y in SPR for i, w in enumerate(P.TAGE[y]) if w in quelle}
            for i in gesagt[x] - in_quelle:
                if i not in {d.weekday() for d in andere + [eigen]}:
                    f.append(f"{m['id']}.{x} 说 {P.TAGE[x][i]}，依据是 {[str(d) for d in andere]}")
            for woran, abstand in ((GLEICH[x], 0), (VORTAG[x], 1)):
                if re.search(woran, t, re.I) and eigen - dt.timedelta(days=abstand) not in andere:
                    f.append(f"{m['id']}.{x} 说「{woran}」，依据是 {[str(d) for d in andere]}")
        if not gesagt['zh'] == gesagt['de'] == gesagt['en']:
            f.append(f"{m['id']} 三种语言说的星期不一样")
    return n, f


# ================================================================ 对原料
@pruefe('每个原文链接在原料里都真有，是 https，不带跟踪参数', roh=True)
def _(s):
    f, n = [], 0
    for m in s.alle.values():
        for u, _ in s.adressen(m) + [(m['url'], '')]:
            n += 1
            if H.norm(u) not in s.roh and not s.unveraendert(m):
                f.append(f"{m['id']} 原料里没有：{u}")
            if not u.startswith('https://'):
                f.append(f"{m['id']} 不是 https：{u}")
            if u != P.sauber_url(u):
                f.append(f"{m['id']} 带着跟踪参数：{u}")
        if 'news.google.com' in m['url']:
            s.hinweise.append(f"{m['id']} 的主链接是 Google 新闻跳转：这件事只有中文媒体经检索桥在报")
        for b in m['berichte']:
            if b['umleitung'] != ('news.google.com' in b['url']):
                f.append(f"{m['id']} umleitung 标错：{b['quelle']}")
    return n, f


def woerter(t):
    t = re.sub('[äöüßÄÖÜ]', '', html.unescape(re.sub('<[^>]+>', '', t))).lower()          # Golem 的旧抓取丢了变音字母
    return [x for x in re.split(r'[^0-9a-zà-ÿ\u4e00-\u9fff]+', t) if x]


@pruefe('来源是真名，原文标题和原料一致', roh=True)
def _(s):
    f, n = [], 0
    for m in s.alle.values():
        for b in m['berichte'] + m['stuetzen']:
            n += 1
            i = (s.roh.get(H.norm(b['url'])) or [None])[0]
            if not i:
                if not s.unveraendert(m):
                    f.append(f"{m['id']} 原料里没有 {b['url']}")
                continue
            if i['src'] == '每小时':
                if b['originaltitel'] != P.WAND.sub('', i['title']):
                    f.append(f"{m['id']} 标题和 live.json 不一样：{b['originaltitel']}")
                continue
            if H.haus(i) != b['quelle']:
                f.append(f"{m['id']} 来源写成 {b['quelle']}，台账是 {H.haus(i)}")
            roh = html.unescape(i['title'])
            kern = P.WAND.sub('', re.sub(r'^\[[^\]]*\]\s*|\s+via @.*$', '', roh))
            if 'gnews' in H.quelle(i):
                kern = kern.rsplit(' - ', 1)[0]
            fremd, fehlt = set(woerter(b['originaltitel'])) - set(woerter(roh)), set(woerter(kern)) - set(woerter(b['originaltitel']))
            if fremd or fehlt:
                f.append(f"{m['id']} 标题对不上：{b['originaltitel']} ≠ {roh}（多 {fremd}，少 {fehlt}）")
        if (m['quelle'], m['url'], m['originaltitel'], m['zeit_utc']) != tuple(m['berichte'][0][k] for k in ('quelle', 'url', 'originaltitel', 'zeit_utc')):
            f.append(f"{m['id']} 主来源不是「几家在报」里的第一家")
    return n, f


@pruefe('时间和台账一致，都写了几点几分', roh=True)
def _(s):
    f, n = [], 0
    for m in s.alle.values():
        for b in [m] + m['berichte']:
            n += 1
            roh = [i for i in s.roh.get(H.norm(b['url']), []) if i.get('pub')]
            if roh and b['zeit_utc'] not in {H.iso(H.zeit(i['pub'])) for i in roh}:
                f.append(f"{m['id']} {b['quelle']} 时间 {b['zeit_utc']}，台账是 {roh[0]['pub']}")
            if any(i['pub'][11:19] == '00:00:00' for i in roh):
                f.append(f"{m['id']} 只有日期，没有钟点")
    return n, f


@pruefe('没有一条晚于「现在」；「多久以前」重算一遍对得上')
def _(s):
    f, n = [] if s.D['jetzt'] == P.jetzt_block(s.jetzt) else ['jetzt 那一块和重算的不一样'], 0
    for m in s.alle.values():
        for b in [m] + m['berichte']:
            n += 1
            z = H.zeit(b['zeit_utc'])
            if z > s.jetzt:
                f.append(f"{m['id']} 晚于现在")
            if {k: b[k] for k in ('zeit_berlin', 'uhr', 'datum', 'minuten_her', 'vor')} != {k: v for k, v in P.zeiten(z, s.jetzt).items() if k != 'zeit_utc'}:
                f.append(f"{m['id']} {b['quelle']} 的时间文字算错了")
    return n, f


@pruefe('「现在」就是台账最后一次抓取的时间', roh=True)
def _(s):
    f, letzte = [], H.jetzt_aus(s.ledger)
    if s.stand > letzte or letzte - s.stand > dt.timedelta(minutes=5) and not s.konto.get('zurueckgestellt'):
        f.append(f'热度算到 {H.iso(s.stand)}，台账最新是 {H.iso(letzte)}')
    if s.jetzt < s.stand or s.jetzt != s.stand and not s.live:
        f.append('「现在」和热度的截止时间不一样，又没有并进每小时的标题')
    return 1, f


@pruefe('「几家在报」：家数等于名单长度，没有重复的家，和记账里的事件一致')
def _(s):
    f, ereig = [], {i: {H.norm(u) for u in us} for i, us in s.konto['ereignisse'].items()} if s.konto else None
    for m in s.alle.values():
        namen = [b['quelle'] for b in m['berichte']]
        if m['haeuser'] != len(namen) or len(set(namen)) != len(namen):
            f.append(f"{m['id']} 写 {m['haeuser']} 家，名单 {namen}")
        if m['haeuser_europa'] != sum(b['europa'] for b in m['berichte']):
            f.append(f"{m['id']} 欧洲家数错")
        us = {H.norm(b['url']) for b in m['berichte']}
        if ereig is not None and len(namen) > 1 and not m.get('nur_original') and not any(us <= v for v in ereig.values()):
            f.append(f"{m['id']} 的名单在记账的事件里找不到")
    return len(s.alle), f


@pruefe('依据写得老实：标「摘要」的真有摘要', roh=True)
def _(s):
    f = []
    for m in s.alle.values():
        da = [u for u in [b['url'] for b in m['berichte']] + ([m['original']['url']] if m['original'] else []) if s.auszug and s.auszug.get(H.norm(u))]
        if m['grundlage'] == 'auszug' and not da and s.auszug is not None and not s.unveraendert(m):
            f.append(f"{m['id']} 标了摘要，其实没有")
        if m['grundlage'] not in (('original',) if m.get('nur_original') else ('auszug', 'titel')):
            f.append(f"{m['id']} grundlage 写错")
    return len(s.alle), f


@pruefe('每条都和 AI 有关，没有广告和博彩', roh=True)
def _(s):
    f = []
    for m in s.alle.values():
        t = ' '.join(s.rohtext(b['url']) for b in m['berichte']) + ' ' + ' '.join(m['titel'][x] for x in SPR)
        if not H.KI.search(t) and not any(H.quelle(i) in H.NUR_KI for b in m['berichte'] for i in s.roh.get(H.norm(b['url']), []) if i['src'] != '每小时') and not s.unveraendert(m):
            f.append(f"{m['id']} 看不出和 AI 有关：{t[:80]}")
        if re.search(r'casino|betting|sportwetten|gutschein|rabattcode|promo code|sponsored|anzeige:|博彩|彩票|优惠券', ' '.join([m['originaltitel']] + [m['titel'][x] for x in SPR]), re.I):
            f.append(f"{m['id']} 像广告")
    return len(s.alle), f


# ================================================================ 各页
@pruefe('同一条新闻在各处内容相同；同一件事只有一条；标题不重样')
def _(s):
    f, n, kopf = [], 0, {}
    for name, liste in s.listen.items():
        ids = [m['id'] for m in liste]
        if len(ids) != len(set(ids)):
            f.append(f'{name} 里有重复')
        for m in liste:
            n += 1
            if m != s.alle[m['id']]:
                f.append(f"{name} 里的 {m['id']} 和别处不一样")
    for m in s.alle.values():
        if H.norm(m['url']) in kopf:
            f.append(f"{m['id']} 和 {kopf[H.norm(m['url'])]} 是同一篇")
        kopf[H.norm(m['url'])] = m['id']
    for m in s.alle.values():
        for b in m['berichte'][1:]:
            if kopf.get(H.norm(b['url']), m['id']) != m['id']:
                f.append(f"{kopf[H.norm(b['url'])]} 已经算在 {m['id']} 的「几家在报」里")
    for x in SPR:
        t = [m['titel'][x] for m in s.alle.values()]
        f += [f'{x} 有两条标题一样：{y}' for y in {y for y in t if t.count(y) > 1}]
    return n, f


@pruefe('今天：一条头条、四条要闻，时间线最新的在前，都在写明的一天之内')
def _(s):
    f, h, heute = [], s.D['heute'], s.listen['heute']
    l = h['zeitleiste']
    if len(h['wichtig']) != 4:
        f.append(f"要闻 {len(h['wichtig'])} 条")
    if not 5 <= len(l) <= 45:
        f.append(f'时间线 {len(l)} 条')
    if len(l) < 20:
        s.hinweise.append(f'时间线只有 {len(l)} 条，这天新闻少，或者收得太紧')
    if [m['zeit_utc'] for m in l] != sorted((m['zeit_utc'] for m in l), reverse=True):
        f.append('时间线顺序不对')
    null = s.stand.astimezone(H.BERLIN).replace(hour=0, minute=0, second=0, microsecond=0)
    aelteste = min(H.zeit(m['zeit_utc']) for m in heute)
    if aelteste < min(null, s.stand - TAG):
        f.append(f"有一条太老：{min(heute, key=lambda m: m['zeit_utc'])['id']}")
    gestern = [m['id'] for m in heute if H.zeit(m['zeit_utc']) < null]
    if bool(gestern) != ('letzten 24 Stunden' in h['abschluss']['de']):
        f.append(f'收尾话说的范围不对：零点以前的有 {len(gestern)} 条')
    if h['datum'] != s.stand.astimezone(H.BERLIN).date().isoformat():
        f.append('heute.datum 不对')
    if h['anzahl'] != len(heute) or any(str(len(heute)) not in h['abschluss'][x] for x in SPR):
        f.append('条数不对')
    if [m['zeit_utc'] for m in sorted(heute, key=lambda m: m['zeit_utc'], reverse=True)] != [s.alle[i]['zeit_utc'] for i in h['reihenfolge']] or set(h['reihenfolge']) != {m['id'] for m in heute}:
        f.append('reihenfolge 不对')
    w = sum(len(m[feld]['de'].split()) for m in heute for feld in R.WAS)
    if h['lesezeit_minuten'] != max(1, round(w / 220)):
        f.append(f'几分钟看完：写 {h["lesezeit_minuten"]}，按字数是 {round(w / 220)}')
    return len(heute), f


@pruefe('欧洲：都是欧洲来源、都在 48 小时里、都有地点，最新的在前，各国条数对')
def _(s):
    f, e = [], s.D['europa']
    l, ab = e['meldungen'], s.jetzt - 2 * TAG
    if e['anzahl'] != len(l) or not l:
        f.append(f'{len(l)} 条')
    if len(l) < 15:
        s.hinweise.append(f'欧洲只有 {len(l)} 条')
    if (e['fenster_stunden'], e['von_utc'], e['bis_utc']) != (48, H.iso(ab), H.iso(s.jetzt)):
        f.append('时间窗的起止不对')
    if [m['zeit_utc'] for m in l] != sorted((m['zeit_utc'] for m in l), reverse=True):
        f.append('顺序不对')
    for m in l:
        if not m['europa']:
            f.append(f"{m['id']} 不是欧洲来源")
        if not m['ort'] or m['ort_art'] not in ('geschehen', 'redaktion'):
            f.append(f"{m['id']} 没有地点")
        if H.zeit(m['zeit_utc']) < ab:
            f.append(f"{m['id']} 太老")
    if l and e['neueste'] != l[0]['id']:
        f.append('neueste 不对')
    if e['laender'] != P.laender_liste(l) or s.D['ui']['europa']['vorspann'] != P.vorspann(e['laender']):
        f.append('各国条数，或开头那句里的国家不对')
    if set(e['ohne_quelle']) & {m['land'] for m in l}:
        f.append('ohne_quelle 不对')
    for m in l:
        if m.get('nur_original') and (m['titel'] != {x: P.am_stueck(m['originaltitel'], m['sprache']) for x in SPR} or any(m['satz'].values()) or any(m['warum'].values()) or m['grundlage'] != 'original'):
            f.append(f"{m['id']} 只有原文标题，别的栏该空着")
    return len(l) + 1, f


@pruefe('热度：每个数字和重算的一样', roh=True)
def _(s):
    f, h, r = [], s.D['hitze'], s.rechnung
    if [(t['datum'], t['von_utc'], t['bis_utc'], t['haeuser_mit_ki'], t['duenn']) for t in h['tage']] != [(t['datum'], t['von'], t['bis'], t['haeuser_mit_ki'], t['duenn']) for t in r['tage']]:
        f.append('七天表头不对')
    if len(h['tage']) != 7 or len(h['themen']) != 17:
        f.append('不是 7 天 17 个题材')
    for a, b in zip(h['themen'], r['themen']):
        if (a['thema'], a['tage'], a['veraenderung']) != (b['thema'], b['tage'], b['veraenderung']):
            f.append(f"{b['name']} 的数不对")
        soll = [m['id'] for m in sorted((m for m in s.eigene if a['thema'] in m['themen']), key=lambda m: m['zeit_utc'], reverse=True)]
        if sorted(a['ids']) != sorted(soll):
            f.append(f"{b['name']} 的 ids 不对")
    reihe = {t['thema']: t for t in r['themen']}
    for name in ('rauf', 'runter'):
        if [x['thema'] for x in h[name]] != r[name]:
            f.append(f"{name} 是 {[x['thema'] for x in h[name]]}，重算是 {r[name]}")
        for x in h[name]:
            v, g = reihe[x['thema']]['tage'][-1], reihe[x['thema']]['tage'][-2]
            if (x['wert'], x['wert_gestern'], x['haeuser'], x['haeuser_gestern'], x['veraenderung']) != (v['wert'], g['wert'], v['haeuser'], g['haeuser'], v['wert'] - g['wert']):
                f.append(f"{x['thema']} 的升降不对")
    if len(h['top10']) != len(r['top10']):
        f.append(f"十件事有 {len(h['top10'])} 件，重算有 {len(r['top10'])} 件")
    if len(h['top10']) < 10:
        s.hinweise.append(f"十件事只有 {len(h['top10'])} 件：这两天凑不满十件")
    for a, b in zip(h['top10'], r['top10']):
        if any(a[k] != b[k] for k in ('rang', 'rang_gestern', 'veraenderung', 'status', 'wert', 'haeuser', 'verlauf')) or a['erster_bericht_utc'] != b['erster_bericht']:
            f.append(f"第 {b['rang']} 名不对")
        if a['haeuser'] != a['meldung']['haeuser'] or {H.norm(x['url']) for x in a['meldung']['berichte']} - {H.norm(x['url']) for x in b['berichte']}:
            f.append(f"第 {b['rang']} 名的家数或名单不对")
    if [H.iso(s.stand - dt.timedelta(hours=8 * k)) for k in range(6, -1, -1)] != [v['zeit_utc'] for v in h['verlauf_zeiten']]:
        f.append('七个走势点的时间不对')
    if h['kreis'] != r['kreis']:
        f.append('参加对比的来源不对')
    if h['erklaerung']['satz'] != P.FEST['erklaerung']['satz'] or not any(str(len(r['kreis'])) in d['zh'] for d in h['erklaerung']['details']):
        f.append('给读者看的算法说明不对')
    return 7 * 17 + len(h['top10']), f


@pruefe('热度总结和升降原因：话里的数都在表里，三种语言一样，每句都点得到新闻，不提占比 0% 的题材', roh=True)
def _(s):
    f, h, r = [], s.D['hitze'], s.rechnung
    zs, kreis, stoff = h['zusammenfassung'], set(h['kreis']), lambda x: R.worte(s.alle[b['id']] for b in x['belege'] if b['id'] in s.alle)
    if not 3 <= len(zs) <= 5:
        f.append(f'总结有 {len(zs)} 句')
    wem = {H.norm(u): i for i, us in s.konto['ereignisse'].items() for u in us}
    alles = R.zahlen_erlaubt(r, [t['thema'] for t in r['themen']] + [t['id'] for t in r['top10']])
    for x in zs:
        f += [f"{y}：{x['zh'][:40]}" for y in R.zahlfehler(x, alles, stoff(x)) + R.nullfehler(x, r, P.THEMA)] + ([] if x['belege'] else ['有一句没有依据：' + x['zh']])
    for name in ('rauf', 'runter'):
        for x in h[name]:
            f += [f"{x['thema']} 的原因 {y}" for y in R.grundfehler(x['grund'], '升' if name == 'rauf' else '降') + R.zahlfehler(x['grund'], R.zahlen_erlaubt(r, [x['thema']]), stoff(x))]
            if not x['belege']:
                f.append(f"{x['thema']} 的原因没有依据")
            elif x['belege'][0]['quelle'] not in kreis:
                f.append(f"{x['thema']} 头一条依据的来源不参加对比")
    return len(zs) + 6, f


# ================================================================ 我的、界面
def baue(D, s, rolle, themen, anzahl, ton, sprache, mit=False):
    M, V = D['meins'], D['meins']['vorlage']
    satz = lambda liste, i: next(x for x in M[liste] if x['id'] == i)['im_satz'][s]
    w = {a['id']: a['url'] for a in M['adressen']}
    w.update(anzahl=anzahl, rolle=satz('rollen', rolle), ton=satz('toene', ton), sprache=satz('sprachen', sprache), themen=V['themen_trenner'][s].join(next(t for t in M['themen'] if t['id'] == k)['name'][s] for k in themen))
    th = 'themen_egal' if not themen else 'themen_eins' if len(themen) == 1 else 'themen'
    teile = {**V['saetze'], **(V['saetze_mit_meldungen'] if mit else {})}
    return V['trenner'][s].join(re.sub(r'\{(\w+)\}', lambda m: str(w[m[1]]), teile[th if k == 'themen' else k][s]) for k in V['reihenfolge'])


@pruefe('拼提示词：所有选法都拼得出来，没有漏填的花括号，三个数据地址都在')
def _(s):
    f, n, M = [], 0, s.D['meins']
    ids = [t['id'] for t in M['themen']]
    if ids != [t['id'] for t in s.D['themen']]:
        f.append('话题清单和题材不一致')
    for x, r, th, a, t, a2, mit in itertools.product(SPR, M['rollen'], [[], ids[:1], ids[:3], ids], M['anzahl'], M['toene'], M['sprachen'], (False, True)):
        n += 1
        p = baue(s.D, x, r['id'], th, a, t['id'], a2['id'], mit)
        if re.search(r'[{}]|\bundefined\b|  |。。|\.\.|，。| \.', p):
            f.append(f'{x} 拼得不通：{p[:120]}')
        if not mit and any(y['url'] not in p for y in M['adressen']):
            f.append(f'{x} 少了数据地址')
    v = M['vorauswahl']
    f += [f'{x} 默认那段和 beispiel_prompt 不一样' for x in SPR if baue(s.D, x, v['rolle'], v['themen'], v['anzahl'], v['ton'], v['sprache'][x]) != M['beispiel_prompt'][x]]
    return n, f


@pruefe('八张提示词卡：没有漏填的花括号，示例提到的来源都列了链接')
def _(s):
    f, K = [], s.D['meins']['karten']
    if len(K) != 8:
        f.append(f'有 {len(K)} 张')
    name = {q['name'][x]: q['haus'] for q in H.QUELLEN for x in SPR}
    weg = set()
    for k in K:
        weg |= {b['id'] for b in k['belege'] if b['id'] not in s.alle}
        for x in SPR:
            p, b = k['prompt'][x], k['beispiel'][x]
            if not re.findall(r'https://\S+', p):
                f.append(f"{k['id']}.{x} 没有网址")
            if '{' in p + b:
                f.append(f"{k['id']}.{x} 有漏填的花括号")
            da = {y['quelle'] for y in k['belege']}
            genannt = {q for n_, q in name.items() if re.search(r'(?:原文：|Original: |[（(]|^- )(?:《)?' + re.escape(n_) + r'(?:》)?(?=[)）\n]|$)', b, re.M)}
            if genannt - da:
                f.append(f"{k['id']}.{x} 示例提到 {genannt - da}，belege 里没有")
        for b in k['belege']:
            if not b['url'].startswith('https://'):
                f.append(f"{k['id']} 的依据没有链接：{b['id']}")
    if weg:
        s.hinweise.append(f"提示词卡的示例用到 {len(weg)} 条已经不在这一包里的新闻：点过去要走原文链接，不能跳站内")
    return 3 * len(K), f


@pruefe('界面文字：要有的都有，三种语言要填的位置一样，没有看不懂的词，德语用 du')
def _(s):
    f, n, U = [], 0, s.D['ui']
    erlaubt = {'n', 'm', 'uhr', 'gesamt', 'ort', 'sprache', 'quelle', 'vor', 'titel', 'adresse'}
    for p, t in texte(U):
        n += 1
        platz = [set(re.findall(r'\{(\w+)\}', t[x])) for x in SPR]
        if platz[0] != platz[1] or platz[1] != platz[2] or platz[0] - erlaubt:
            f.append(f'ui.{p} 要填的位置不一致')
        if re.search(r'\b(?:Sie|Ihre?[nmrs]?|Ihnen)\b(?! ?(?:sind|sieht|lässt))', t.get('de', '')):
            f.append(f"ui.{p} 德语该用 du：{t['de']}")
    for p, t in texte({k: s.D[k] for k in ('ui', 'hitze', 'meins')}):
        if re.search(r'信源等级|分数|簇|\btoken 数|Cluster|Score\b', ' '.join(t.get(x, '') for x in SPR)) and p.startswith(('ui.', 'hitze.', 'meins.t', 'meins.r')):
            f.append(f'{p} 有看不懂的词')
    return n, f


@pruefe('能点的都点得到：依据、来源表、题材、页脚链接')
def _(s):
    f, n, themen = [], 0, {t['id'] for t in s.D['themen']}
    for m in s.alle.values():
        n += 1
        if not m['themen'] or m['themen'][0] != m['thema'] or set(m['themen']) - themen:
            f.append(f"{m['id']} 题材不对")

    def gehe(k):
        nonlocal n
        if isinstance(k, dict):
            for b in k.get('belege', []):
                n += 1
                m = s.alle.get(b['id'])
                if not m and b['id'] in s.abgelaufen:                         # 并了新标题、「现在」往后拨了，过了两天的下去了
                    s.hinweise.append(f"依据 {b['id']} 已经过了两天，不在页面上了，点过去走原文链接")
                elif not m:
                    f.append(f"依据里没有这条：{b['id']}")
                elif b['titel'] != m['titel'] or b['url'] not in {u for u, _ in s.adressen(m)}:
                    f.append(f"依据的标题或链接不对：{b['id']}")
            for v in k.values():
                gehe(v)
        elif isinstance(k, list):
            for v in k:
                gehe(v)
    gehe(s.D['hitze'])
    q = {x['quelle']: x for x in s.D['quellen']}
    if s.D['quellen'] != P.quellen_liste(s.alle.values()):
        f.append('来源表和新闻里的来源不一致')
    for m in s.alle.values():
        for b in m['berichte']:
            x = q.get(b['quelle'])
            if x and (b['land'], b['europa'], b['quelle_name']) != (x['land'], x['europa'], x['quelle_name']) or x and b['sprache'] != x['sprache'] and not m.get('nur_original'):
                f.append(f"{m['id']} 里 {b['quelle']} 的国家或语言和来源表不一样")
            if x and x['land'] not in P.FEST['laender']:
                f.append(f"{b['quelle']} 不知道是哪个国家的，去 来源.json 加一行")
    if s.repo and s.repo.is_dir():
        for u in [v for k, v in s.D['links'].items() if k != 'fehler_post'] + [a['url'] for a in s.D['meins']['adressen']]:
            n += 1
            if not u.startswith('https://news.aiimmigrant.de/'):
                if not u.startswith('https://github.com/'):
                    f.append(f'不认识的地址：{u}')
                continue
            pfad, _, anker = u[len('https://news.aiimmigrant.de/'):].partition('#')
            datei = s.repo / pfad / 'index.html' if pfad.endswith('/') or not pfad else s.repo / pfad
            if not datei.is_file():
                f.append(f'站点仓库里没有这个文件：{u}')
            elif anker and f'id="{anker}"' not in datei.read_text(encoding='utf-8'):
                f.append(f'页面里没有 #{anker}')
    return n, f


@pruefe('没有不该出现的名字；界面、提示词、说明里不写任何 AI 模型的名字')
def _(s):
    f, n, namen = [], 0, VERBOTEN or []
    if VERBOTEN is None and s.ledger is not None:                             # 每小时那一步手边没有台账，也没有名单：标题进来以前，快讯自己查过一遍
        f.append('不能写的名字.py 不见了，这一项没法查')
    alles = json.dumps(s.D, ensure_ascii=False)
    f += [f'数据里有第 {i + 1} 个不该出现的名字' for i, m in enumerate(namen) if re.search(m, re.sub(r'https?://[^"\s]+', '', alles), re.I)]
    for d in sorted(HIER.glob('*')):
        if d.is_file():
            n += 1
            t = d.read_text(encoding='utf-8')
            f += [f'{d.name} 里有第 {i + 1} 个不该出现的名字' for i, m in enumerate(namen) if re.search(m, t + ' ' + d.name, re.I)]
    M = s.D['meins']
    teile = {'ui': s.D['ui'], 'meins': {k: v for k, v in M.items() if k != 'karten'}, 'karten': [{k: v for k, v in x.items() if k not in ('beispiel', 'belege')} for x in M['karten']], 'erklaerung': s.D['hitze']['erklaerung']}
    for k, t in teile.items():
        n += 1
        t = json.dumps(t, ensure_ascii=False)
        f += [f'{k}：{t[max(0, x.start() - 20):x.end() + 20]!r}' for x in re.finditer(MODELLE, t, re.I)]
    return n, f


# ================================================================
def alles(s, laut=True, roh=True):
    """全部跑一遍。返回没过的项数。roh=False：手边没有台账，只跑不要它的那些。"""
    schlecht, folge = 0, [x for x in PRUEFUNGEN if roh or not x[2]]
    for name, f, _ in folge:
        try:
            n, fehler = f(s)
        except Exception as e:
            n, fehler = 0, [f'查到一半出错：{type(e).__name__} {e}']
        if not n and not fehler:
            fehler = ['什么都没查到']
        if laut or fehler:
            print('通过' if not fehler else '不过', '|', name, f'（{n} 处）')
            for x in fehler[:20]:
                print('      -', x)
            if len(fehler) > 20:
                print(f'      还有 {len(fehler) - 20} 处')
        schlecht += bool(fehler)
    for x in dict.fromkeys(s.hinweise):
        print('提醒 |', x)
    print(f'\n{len(folge)} 项，' + ('全部通过。' if not schlecht else f'{schlecht} 项没过。'))
    return schlecht


ZEITFELDER = {'zeit_berlin', 'uhr', 'datum', 'minuten_her', 'vor'}


def ohne_zeit(k):
    return {a: ohne_zeit(v) for a, v in k.items() if a not in ZEITFELDER} if isinstance(k, dict) else [ohne_zeit(v) for v in k] if isinstance(k, list) else k


def leicht(alt, neu, live):
    """每小时并标题以后查的：不用台账、不联网。当天那一包已经过了全套检查，这里只看并进来的有没有弄坏它。返回没过的项数。"""
    f = []
    for k in ('herkunft', 'themen', 'meins', 'links', 'heute'):
        if ohne_zeit(alt[k]) != ohne_zeit(neu[k]):
            f.append(f'{k} 被改了，这一步只该动欧洲')
    ohne_ids = lambda h: ohne_zeit({**h, 'themen': [{k: v for k, v in t.items() if k != 'ids'} for t in h['themen']]})
    if ohne_ids(alt['hitze']) != ohne_ids(neu['hitze']):
        f.append('热度被改了，这一步只该动欧洲')
    da = {m['id']: m for m in alt['europa']['meldungen']}
    von = {e['url']: e for e in live.get('items', [])}
    for m in neu['europa']['meldungen']:
        if m.get('nur_original'):
            e = von.get(m['url']) or next((e for e in live['items'] if H.norm(e['url']) == H.norm(m['url'])), None)
            if not e or P.WAND.sub('', e['title']) != m['originaltitel'] or H.iso(H.zeit(e['published_utc'])) != m['zeit_utc'] or e['lang'] != m['sprache']:
                f.append(f"{m['id']} 和 live.json 对不上")
        elif ohne_zeit(m) != ohne_zeit(da.get(m['id'])):
            f.append(f"{m['id']} 被改了")
    for x in f:
        print('不过 |', x)
    s = Stoff(neu, None, None, live=live, js='window.DATEN = ' + json.dumps(neu, ensure_ascii=False) + ';')
    s.abgelaufen = set(da)
    return len(f) + alles(s, laut=False, roh=False)
