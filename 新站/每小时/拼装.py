#!/usr/bin/env python3
"""把答好的题和算好的热度拼成 daten.json。只拼，不判断：能不能用由 检查.py 说。

两个入口：
    paket(...)        一天的整包
    mit_live(...)     把每小时进来的欧洲标题并进现成的一包（无人值守，不答题）
"""
import collections, copy, datetime as dt, hashlib, html, json, os, pathlib, re

import 归组, 热度 as H

HIER = os.path.dirname(os.path.abspath(__file__))
SPR = ('zh', 'de', 'en')
HAN = '[\u4e00-\u9fff]'


def lies(name):
    with open(os.path.join(HIER, name), encoding='utf-8') as d:
        return json.load(d)


FEST = lies('固定.json')
JE_HAUS = {q['haus']: q for q in H.QUELLEN}
THEMA = {t['id']: t['name'] for t in FEST['themen']}
EUROPA = set(FEST['europa'])
LEER = {s: '' for s in SPR}


# ---------------------------------------------------------------- 来源
def quelle(haus):
    """来源表里没有的，按名字猜一份：Google 新闻跳转里会冒出没见过的中文媒体。"""
    q = JE_HAUS.get(haus)
    if q:
        return q
    zh = bool(re.search(HAN, haus))
    return {'haus': haus, 'name': {s: haus for s in SPR}, 'kuerzel': haus[:1] if zh else haus[:2], 'land': 'CN' if zh else '??', 'sprache': 'zh' if zh else 'en', 'startseite': '', 'geraten': True}


def kurz(u):
    """网址的指纹：记「哪些已经判断过」，不用把几百条网址都存下来。"""
    return hashlib.sha1(H.norm(u).encode()).hexdigest()[:10]


def in_europa(haus):
    return quelle(haus)['land'] in EUROPA


def land_name(k):
    return FEST['laender'][k]['name'] if k in FEST['laender'] else {s: k for s in SPR}


# ---------------------------------------------------------------- 时间
TAGE = {'zh': ['周' + x for x in '一二三四五六日'], 'de': ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag'],
        'en': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']}
KURZ = {'zh': TAGE['zh'], 'de': [x[:2] for x in TAGE['de']], 'en': [x[:3] for x in TAGE['en']]}
MONATE = {'de': 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember'.split(),
          'en': 'January February March April May June July August September October November December'.split()}


def vor(z, jetzt):
    """「15 分钟前」「昨天 20:14」。写法和 ui.zeit 一样。"""
    b, j, U = z.astimezone(H.BERLIN), jetzt.astimezone(H.BERLIN), FEST['ui']['zeit']
    m, t, uhr = int((jetzt - z).total_seconds() // 60), (j.date() - b.date()).days, b.strftime('%H:%M')
    fuelle = lambda k, **w: {s: re.sub(r'\{(\w+)\}', lambda x: str(w[x[1]]), U[k][s]) for s in SPR}
    if m < 1:
        return dict(U['gerade_eben'])
    if m < 60:
        return fuelle('vor_minuten' if m > 1 else 'vor_minuten_eins', n=m)
    if m < 720:
        return fuelle('vor_stunden' if m >= 120 else 'vor_stunden_eins', n=m // 60)
    if t <= 2:
        return fuelle(('heute_um', 'gestern_um', 'vorgestern_um')[t], uhr=uhr)
    return {'zh': f'{b.month}月{b.day}日 {uhr}', 'de': f'{b.day}.{b.month}., {uhr} Uhr', 'en': f"{b.day} {MONATE['en'][b.month - 1][:3]}, {uhr}"}


def zeiten(z, jetzt):
    b = z.astimezone(H.BERLIN)
    return {'zeit_utc': H.iso(z), 'zeit_berlin': b.isoformat(), 'uhr': b.strftime('%H:%M'), 'datum': b.date().isoformat(),
            'minuten_her': int((jetzt - z).total_seconds() // 60), 'vor': vor(z, jetzt)}


def jetzt_block(jetzt):
    b = jetzt.astimezone(H.BERLIN)
    tag = {s: TAGE[s][b.weekday()] for s in SPR}
    text = {'zh': f'{b.year}年{b.month}月{b.day}日', 'de': f"{b.day}. {MONATE['de'][b.month - 1]} {b.year}", 'en': f"{b.day} {MONATE['en'][b.month - 1]} {b.year}"}
    uhr = b.strftime('%H:%M')
    return {'zeit_utc': H.iso(jetzt), 'zeit_berlin': b.isoformat(), 'uhr': uhr, 'datum': b.date().isoformat(), 'zeitzone': 'Europe/Berlin',
            'wochentag': tag, 'datum_text': text, 'datum_lang': {'zh': f"{text['zh']}，{tag['zh']}", 'de': f"{tag['de']}, {text['de']}", 'en': f"{tag['en']}, {text['en']}"},
            'text': {'zh': f'柏林时间 {uhr}', 'de': f'{uhr} Uhr in Berlin', 'en': f'{uhr} in Berlin'}}


# ---------------------------------------------------------------- 标题和链接
MIT_FRAGE = H.MIT_FRAGE


def sauber_url(u):
    """去掉跟踪参数。少数网站的参数就是文章编号，那几家留着。"""
    u = html.unescape(u).split('#')[0]
    return u if re.match(r'https?://(?:www\.)?(?:' + '|'.join(map(re.escape, MIT_FRAGE)) + ')/', u) else u.split('?')[0]


def _ohne(w):
    return re.sub('[äöüßÄÖÜ]', '', w)


def umlaute_zurueck(titel, url):
    """Golem 的旧抓取丢了 ä、ö、ü、ß。它自己的网址里写着 ae、oe、ue、ss，照着补回来；补不出的那个词原样留下。"""
    teile = re.findall(r'[a-z0-9]+', H.slug(url).lower())
    formen = {}
    for s in teile:
        stellen = [m.span() for m in re.finditer('ae|oe|ue|ss', s)]
        for maske in range(1, 1 << min(len(stellen), 6)):
            w, ende = '', 0
            for n, (a, b) in enumerate(stellen[:6]):
                w += s[ende:a] + ({'ae': 'ä', 'oe': 'ö', 'ue': 'ü', 'ss': 'ß'}[s[a:b]] if maske >> n & 1 else s[a:b])
                ende = b
            w += s[ende:]
            formen.setdefault(_ohne(w), []).append(w)
    ganz = set(teile)

    def ersetze(m):
        w = m.group()
        if w.lower() in ganz or w.lower() not in formen:
            return w
        neu = max(formen[w.lower()], key=len)
        if neu[0] in 'äöü':                         # 头一个字母丢了，大小写看不出来：名词大写，几个常见的小词小写
            return neu if re.match(r'(?:über|öfter|ähnlich|übrig|äußer|älter|öffentlich)', neu) and m.start() else neu[0].upper() + neu[1:]
        return neu[0].upper() + neu[1:] if w[0].isupper() else neu
    return re.sub(r'[A-Za-zÀ-ÿ]+', ersetze, titel)


WAND = re.compile(r'^(?:\(g\+\)|heise\+\s*\|)\s*')                              # 标题前面的付费标记：Golem 写「(g+)」，heise 写「heise+ |」


def originaltitel(b):
    """原文标题，一字不改；只去掉抓取时加的来源名、付费标记和「via @…」。"""
    t = H.saubere(b['roh'])
    if 'gnews' in b['quelle']:
        t = t.rsplit(' - ', 1)[0]
    t = WAND.sub('', re.sub(r'\s+via @.*$', '', re.sub(r'<[^>]+>', '', t)))
    if b['quelle'] == 'Claude Code Release' and re.match(r'v?\d', t):       # 发布页的标题只有版本号
        t = 'Claude Code ' + t
    return umlaute_zurueck(t, b['url']) if b['quelle'] == 'Golem' and not re.search('[äöüßÄÖÜ]', t) else t


def kostet(b):
    """来源自己标明了要付费。"""
    return bool(WAND.match(re.sub(r'^\[[^\]]+\]\s*', '', b['roh'])) or quelle(b['haus']).get('bezahlt') or re.search(r'faz\.net/(?:premium|pro)/|/plus/|accg-\d', b['url']))


# ---------------------------------------------------------------- 一条新闻
def eintrag(q, url, titel, z, jetzt, sprache=None):
    """「几家在报」里的一行。q 是来源表里的一家。"""
    return {'quelle': q['haus'], 'quelle_name': dict(q['name']), 'land': q['land'], 'europa': q['land'] in EUROPA, 'sprache': sprache or q['sprache'],
            'url': sauber_url(url), 'umleitung': 'news.google.com' in url, 'originaltitel': titel, **zeiten(z, jetzt)}


def bericht(b, jetzt):
    return eintrag({**quelle(b['haus']), 'haus': b['haus']}, b['url'], originaltitel(b), b['zeit'], jetzt)


def amtlich(haus):
    """公司、机构自己的发布渠道，不是媒体转述。"""
    return quelle(haus).get('art') in ('firma', 'amt')


def erste_hand_adressen():
    """往期里的新闻只有网址：这些网站上的就是一手。来源表里的公司、机构，加上论文和代码的原始出处。"""
    l = [h for q in H.QUELLEN if q.get('art') in ('firma', 'amt') for h in [_host(q['startseite']), *(q.get('hosts') or ())] if h]
    return sorted({h.removeprefix('www.') for h in l} | {'arxiv.org', 'github.com'})


def gezaehlt(ledger, fenster, jetzt, behalten):
    """扫了几条、留了几条。扫的：「今天」那一栏看的同一段时间里，抓取台账新收的不同网址，有没有 AI 都算。"""
    von = tagesanfang(jetzt) if fenster == 'heute' else jetzt - dt.timedelta(hours=24)
    n = len({H.norm(i['url']) for i in ledger if i.get('pub') and von < H.zeit(i['pub']) <= jetzt})
    return {'gelesen': n, 'behalten': behalten, 'von_utc': H.iso(von), 'bis_utc': H.iso(jetzt)}


def tagesanfang(jetzt):
    return jetzt.astimezone(H.BERLIN).replace(hour=0, minute=0, second=0, microsecond=0)


FOTO_BILD = ('文件', '图种', '图注', '图注_de', '图注_en', '谁拍的或谁做的', '日期', '图的页面', '改动', '尺寸')


def fotos():
    """新站/配图.json：网址 → 那条新闻的真图。"""
    if not os.path.exists(os.path.join(HIER, '配图.json')):
        return {}
    return {H.norm(x['原文']): x for x in lies('配图.json')['新闻']}


def foto(x):
    """页面要用的那几样，名字和 配图.json 一样。"""
    return {'图': {k: x['图'].get(k) for k in FOTO_BILD}, '许可': {k: x['许可'].get(k) or '' for k in ('许可', '网址')}, '放心程度': x['放心程度'], '出处小字': {s: x['出处小字'][s] for s in SPR}}


def foto_zu(urls, sammlung=None):
    """一条新闻的几篇报道里，哪篇配了图。有许可的排在「当引用用」前面。"""
    da = [x for x in ((fotos() if sammlung is None else sammlung).get(H.norm(u)) for u in urls) if x]
    da.sort(key=lambda x: x['放心程度'] == '当引用用')
    return foto(da[0]) if da else None


def meldung(g, jetzt, auszug):
    """g 是一条答好的新闻：id、三语文字、题材、地点、配图、berichte（每家一条）、haupt（主来源的网址）。"""
    haupt = next(b for b in g['berichte'] if H.norm(b['url']) == H.norm(g['haupt']))
    ber = [bericht(b, jetzt) for b in [haupt] + [b for b in g['berichte'] if b is not haupt]]
    k, q = ber[0], quelle(haupt['haus'])
    woraus = [b['url'] for b in ber] + ([g['original']['url']] if g.get('original') else [])
    return {'id': g['id'], 'titel': g['titel'], 'satz': g['satz'], 'warum': g['warum'], 'quelle': k['quelle'], 'quelle_name': k['quelle_name'],
            'land': k['land'], 'land_name': dict(land_name(k['land'])), 'europa': k['europa'], 'sprache': k['sprache'], 'sprache_name': dict(FEST['sprachen'][k['sprache']]),
            'url': k['url'], 'originaltitel': k['originaltitel'], **{x: k[x] for x in ('zeit_utc', 'zeit_berlin', 'uhr', 'datum', 'minuten_her', 'vor')},
            'thema': g['themen'][0], 'themen': list(g['themen']), 'motiv': g['motiv'], 'bildidee': g['bildidee'], 'ort': g.get('ort'), 'ort_art': g['ort_art'],
            'haeuser': len(ber), 'haeuser_europa': sum(b['europa'] for b in ber), 'berichte': ber,
            'grundlage': g.get('grundlage') or ('auszug' if any(auszug.get(H.norm(u)) for u in woraus) else 'titel'), 'bezahlt': kostet(haupt) if g.get('bezahlt') is None else g['bezahlt'],
            'original': g.get('original'), 'zitat': g.get('zitat'), 'stuetzen': g.get('stuetzen') or [],
            'erste_hand': bool(g.get('original')) or any(amtlich(b['quelle']) for b in ber), 'foto': g.get('foto')}


# ---------------------------------------------------------------- 句子里的名单
UND = {'zh': (' 和 ', '、'), 'de': (' und ', ', '), 'en': (' and ', ', ')}


def reihe(namen, s):
    """「德国、法国和英国」「Deutschland, Frankreich und …」。中文只有挨着字母时才空一格。"""
    if len(namen) < 2:
        return ''.join(namen)
    und, komma = UND[s]
    if s == 'zh':
        und = (' ' if re.search('[A-Za-z0-9.]$', namen[-2]) else '') + '和' + (' ' if re.match('[A-Za-z0-9]', namen[-1]) else '')
    return komma.join(namen[:-1]) + und + namen[-1]


def fuelle(t, **werte):
    """把 {n} 这类空位填上。值可以是一个数，也可以是三种语言各一份。"""
    return {s: re.sub(r'\{(\w+)\}', lambda m: str(w[s] if isinstance(w := werte[m[1]], dict) else w), t[s]) for s in SPR}


def laender_liste(meldungen):
    zahl = {}
    for m in meldungen:
        zahl[m['land']] = zahl.get(m['land'], 0) + 1
    return [{'land': k, 'name': dict(land_name(k)), 'anzahl': n} for k, n in sorted(zahl.items(), key=lambda x: (-x[1], x[0]))]


def vorspann(laender):
    wie = lambda k, s: FEST['laender'].get(k, {}).get('in', land_name(k))[s]
    return fuelle(FEST['ui']['europa']['vorspann'], laender={s: reihe([wie(x['land'], s) for x in laender], s) for s in SPR})


def nicht_verglichen(ber, feed, kreis, jetzt):
    """写了 AI、但记录不满两天、没法比前后的来源：先点名欧洲的，中文的和其余的合着说。"""
    drin = {h for a in feed.values() for h in a[3]} - set(kreis)
    aktiv = {b['haus'] for b in ber if b['zeit'] > jetzt - dt.timedelta(hours=48) and not b['nur_tag']} & drin
    folge = [q for q in H.QUELLEN if q['haus'] in aktiv and q['land'] in EUROPA]
    chinesisch, rest = [h for h in aktiv if quelle(h)['land'] in ('CN', 'HK')], [h for h in aktiv if quelle(h)['land'] not in EUROPA | {'CN', 'HK'}]
    E, aus = FEST['erklaerung'], {}
    for s in SPR:
        namen = [q.get('kurz') or q['name'][s] for q in folge[:6]]
        if s == 'zh':
            namen = [q.get('kurz') or (q['haus'] if re.match('[A-Za-z]', q['haus']) else q['name']['zh']) for q in folge[:6]]
        if rest or len(folge) > 6:
            namen.append(E['weitere'][s])
        if chinesisch:
            namen.append(E['weitere_cn'][s])
        aus[s] = reihe(namen, s)
    return aus if aktiv else None


def duenne_tage(tage):
    """哪几天写 AI 的来源不到十家。都落在周末就说「周末」，不然点出是星期几。"""
    d = [t for t in tage if t['duenn']]
    if not d:
        return None
    bis = [H.zeit(t['bis']).astimezone(H.BERLIN) for t in d]
    if all(b.weekday() in (5, 6) or b.weekday() == 0 and b.hour < 20 for b in bis) and any(b.weekday() in (5, 6) for b in bis):
        return dict(FEST['erklaerung']['duenn_wochenende'])
    w = [dt.date.fromisoformat(t['datum']).weekday() for t in d]
    return fuelle(FEST['erklaerung']['duenn'], tage={'zh': reihe([TAGE['zh'][x] for x in w], 'zh'), 'de': 'Am ' + reihe([TAGE['de'][x] for x in w], 'de'), 'en': 'On ' + reihe([TAGE['en'][x] for x in w], 'en')})


# ---------------------------------------------------------------- 整包
def beleg(m, url):
    b = next(x for x in m['berichte'] + m['stuetzen'] if H.norm(x['url']) == H.norm(url))
    return {'id': m['id'], 'titel': m['titel'], 'url': b['url'], 'quelle': b['quelle'], 'quelle_name': b['quelle_name']}


def neueste_zuerst(ms):
    return sorted(ms, key=lambda m: m['zeit_utc'], reverse=True)


def paket(tag):
    """tag：jetzt、herkunft、geschichten[{…}]、aufmacher、wichtig[]、zeitleiste[]、fenster('heute'|'tag')、saetze、
    hitze（热度.rechne 的结果）、ereignis{事件名→新闻 id}、zusammenfassung、gruende{题材→…}、karten、auszug、ber、feed、ohne_quelle"""
    jetzt, r = tag['jetzt'], tag['hitze']
    M = {g['id']: meldung(g, jetzt, tag['auszug']) for g in tag['geschichten']}
    alle = neueste_zuerst(M.values())
    liste = [M[i] for i in tag['zeitleiste']]
    heute = [M[tag['aufmacher']]] + [M[i] for i in tag['wichtig']] + liste
    ab = jetzt - dt.timedelta(hours=48)
    europa = neueste_zuerst(m for m in M.values() if m['europa'] and H.zeit(m['zeit_utc']) >= ab)
    laender = laender_liste(europa)
    ui = copy.deepcopy(FEST['ui'])
    ui['europa']['vorspann'] = vorspann(laender)
    B = jetzt.astimezone(H.BERLIN)
    gruss = FEST['gruss'].get(B.strftime('%m-%d'), FEST['gruss']['sonst'])
    schluss = fuelle(FEST['abschluss'][tag['fenster']], n=len(heute))
    woerter = sum(len(m[f]['de'].split()) for m in heute for f in ('titel', 'satz', 'warum'))
    kette = lambda x: {**{s: x[s] for s in SPR}, 'belege': [beleg(M[i], u) for i, u in x['belege']]}
    reihen = {t['thema']: t for t in r['themen']}

    def bewegung(k):
        a, g, x = reihen[k]['tage'][-1], reihen[k]['tage'][-2], tag['gruende'][k]
        return {'thema': k, 'name': dict(THEMA[k]), 'veraenderung': reihen[k]['veraenderung'], 'wert': a['wert'], 'wert_gestern': g['wert'], 'haeuser': a['haeuser'],
                'haeuser_gestern': g['haeuser'], 'grund': {s: x[s] for s in SPR}, 'belege': [beleg(M[i], u) for i, u in x['belege']]}
    E = FEST['erklaerung']
    namen, duenn = nicht_verglichen(tag['ber'], tag['feed'], r['kreis'], jetzt), duenne_tage(r['tage'])
    details = [fuelle(E['tag'], uhr=B.strftime('%H:%M')), dict(E['einmal']), fuelle(E['kreis'], n=len(r['kreis']), namen=namen) if namen else fuelle(E['kreis_alle'], n=len(r['kreis']))]
    details += ([duenn] if duenn else []) + [dict(E['rang'])]
    hitze = {
        'erklaerung': {'satz': dict(E['satz']), 'details': details},
        'zusammenfassung': [kette(x) for x in tag['zusammenfassung']],
        'tage': [{'datum': t['datum'], 'wochentag': {s: KURZ[s][dt.date.fromisoformat(t['datum']).weekday()] for s in SPR}, 'von_utc': t['von'], 'bis_utc': t['bis'], 'haeuser_mit_ki': t['haeuser_mit_ki'], 'duenn': t['duenn']} for t in r['tage']],
        'themen': [{'thema': t['thema'], 'name': dict(THEMA[t['thema']]), 'tage': t['tage'], 'veraenderung': t['veraenderung'], 'ids': [m['id'] for m in alle if t['thema'] in m['themen']]} for t in r['themen']],
        'rauf': [bewegung(k) for k in r['rauf']], 'runter': [bewegung(k) for k in r['runter']],
        'verlauf_zeiten': [{'zeit_utc': H.iso(z), 'uhr': z.astimezone(H.BERLIN).strftime('%H:%M'), 'datum': z.astimezone(H.BERLIN).date().isoformat()} for z in (jetzt - dt.timedelta(hours=8 * n) for n in range(6, -1, -1))],
        'top10': [{'rang': t['rang'], 'rang_gestern': t['rang_gestern'], 'veraenderung': t['veraenderung'], 'status': t['status'], 'status_name': dict(FEST['status'][t['status']]), 'wert': t['wert'], 'haeuser': t['haeuser'],
                   'verlauf': t['verlauf'], 'erster_bericht_utc': t['erster_bericht'], 'meldung': M[tag['ereignis'].get(t['id'], t['id'])]} for t in r['top10']],
        'kreis': r['kreis'],
    }
    F = FEST['meins']
    return {
        'jetzt': jetzt_block(jetzt), 'herkunft': tag['herkunft'], 'themen': FEST['themen'], 'quellen': quellen_liste(M.values()),
        'heute': {'datum': B.date().isoformat(), 'saetze': tag['saetze'], 'aufmacher': heute[0], 'wichtig': heute[1:5], 'zeitleiste': liste, 'anzahl': len(heute), 'lesezeit_minuten': max(1, round(woerter / 220)),
                  'reihenfolge': [m['id'] for m in neueste_zuerst(heute)], 'abschluss': {s: schluss[s] + ('' if s == 'zh' else ' ') + gruss[s] for s in SPR},
                  'gezaehlt': gezaehlt(tag['ledger'], tag['fenster'], jetzt, len(heute))},
        'europa': {'fenster_stunden': 48, 'von_utc': H.iso(ab), 'bis_utc': H.iso(jetzt), 'anzahl': len(europa), 'neueste': europa[0]['id'] if europa else None, 'laender': laender, 'ohne_quelle': tag['ohne_quelle'], 'meldungen': europa},
        'hitze': hitze,
        'meins': {'themen': FEST['themen'], **F, 'karten': tag['karten']},
        'ui': ui, 'links': FEST['links'], 'erste_hand_adressen': erste_hand_adressen(),
    }


def schreibe(ordner, D, k=None):
    """daten.json、daten.js，给了记账就连它一起写。先写临时文件再换名：断在半路不会留下半份。"""
    ordner = pathlib.Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    t = json.dumps(D, ensure_ascii=False, indent=1)
    for name, inhalt in (('daten.json', t + '\n'), ('daten.js', 'window.DATEN = ' + t + ';\n')) + ((('记账.json', json.dumps(k, ensure_ascii=False, indent=1) + '\n'),) if k else ()):
        tmp = ordner / (name + '.tmp')
        tmp.write_text(inhalt, encoding='utf-8')
        os.replace(tmp, ordner / name)


def quellen_liste(ms):
    ms, haeuser = list(ms), {}
    for m in ms:
        for b in m['berichte']:
            haeuser.setdefault(b['quelle'], b)
    aus = []
    for h in sorted(haeuser, key=lambda h: (not in_europa(h), quelle(h)['land'], h)):
        q = quelle(h)
        aus.append({'quelle': h, 'quelle_name': dict(q['name']), 'kuerzel': q['kuerzel'], 'land': q['land'], 'land_name': dict(land_name(q['land'])), 'europa': q['land'] in EUROPA, 'sprache': q['sprache'],
                    'sprache_name': dict(FEST['sprachen'][q['sprache']]), 'startseite': q['startseite'], 'anzahl': sum(m['quelle'] == h for m in ms)})
    return aus


# ---------------------------------------------------------------- 每小时进来的欧洲标题
LIVE_THEMA = {'recht': 'recht', 'sicherheit': 'sicherheit', 'robotik': 'roboter', 'infrastruktur': 'chips', 'forschung': 'forschung', 'marketing': 'marketing',
              'unternehmen': 'geld', 'modelle': 'modelle', 'gesellschaft': 'arbeit'}        # live.json 的话题 → 我们的题材
LIVE_SONST = ((re.compile(r'hynix|micron|tsmc|asml|\b(?:memory )?chips?\b|\bpuces?\b|halbleiter|semiconductor', re.I), 'chips'),
              (re.compile(r'[$€£] ?\d|\d ?(?:Mrd|Mio|bn\b|billion|million|Milliarde|Million|milliard)', re.I), 'geld'))       # 归到「其他」的再看这两样；还不是，就记成 modelle
GLEICH = 0.18                                                                  # 归组.py 算出来比「可以提」还高这么多，才当成已经有的那件事


def _host(u):
    return re.sub(r'^https?://(?:www\.)?', '', u).split('/')[0]


_JE_HOST = {h: q for q in H.QUELLEN for h in ([_host(q['startseite'])] if q.get('startseite') else []) + list(q.get('hosts') or ())}


def quelle_live(e):
    """live.json 里的一家 → 来源表里的那家。表里没有的，按它自己写的名字、国家先用着。"""
    teile = _host(e['url']).split('.')
    for n in range(len(teile) - 1):
        q = _JE_HOST.get('.'.join(teile[n:]))
        if q:
            return q
    s = e['source']
    return JE_HAUS.setdefault(s['name'], {'haus': s['name'], 'name': {x: s['name'] for x in SPR}, 'kuerzel': s['name'][:2], 'land': s['country'], 'sprache': e['lang'], 'startseite': f"https://{s['domain']}/", 'geraten': True})


def thema_live(e):
    """题材只能从标题猜：先用算热度的那套规则，再看 live.json 自己归的话题。只拿来给页面挑画，不算进热度。"""
    q = quelle_live(e)
    r = H.themen_regel({'title': f"[{(q.get('feeds') or ['?'])[0]}] {e['title']}", 'src': '官方RSS', 'url': e['url']})
    return r or [LIVE_THEMA.get(e.get('topic')) or next((x for m, x in LIVE_SONST if m.search(e['title'])), 'modelle')]


def am_stueck(titel, sprache):
    """法语在 : ; ! ? » 前面和 « 后面空一格，那里不该断行，来源却常给普通空格。只换这几个空格，字一个不动。"""
    return re.sub('(?<=«) | (?=[:;!?»])', '\u00a0', titel) if sprache == 'fr' else titel


def meldung_live(es, jetzt):
    """es：同一件事的几条，第一条当主来源。没有译文：三种语言都放原文标题，nur_original 告诉页面要写明原文是什么语言。"""
    zeilen, da = [], set()
    for e in es:
        q = quelle_live(e)
        weitere = [{'url': x['url'], 'title': x['title'], 'published_utc': x['published_utc'], 'source': {'name': x['name'], 'domain': _host(x['url']), 'country': e['source']['country']}, 'lang': e['lang']}
                   for x in e.get('also_reported_by') or [] if x.get('title') and x.get('published_utc')]         # 现在的 live.json 只给别家的名字和网址，没标题没时间的不算进家数
        for x in [e] + weitere:
            q = quelle_live(x)
            if q['haus'] not in da and H.zeit(x['published_utc']) <= jetzt:
                da.add(q['haus'])
                zeilen.append(eintrag(q, x['url'], WAND.sub('', x['title']), H.zeit(x['published_utc']), jetzt, x['lang']))
    e, k, themen = es[0], zeilen[0], thema_live(es[0])
    zeilen[1:] = sorted(zeilen[1:], key=lambda b: b['zeit_utc'], reverse=True)
    bild = FEST['themenmotiv'][themen[0]]
    return {'id': 'live-' + re.sub('[^a-z0-9]+', '-', str(e['event'] if e.get('event') else e['id']).lower()), 'titel': {s: am_stueck(k['originaltitel'], k['sprache']) for s in SPR}, 'satz': dict(LEER), 'warum': dict(LEER), 'quelle': k['quelle'], 'quelle_name': k['quelle_name'],
            'land': k['land'], 'land_name': dict(land_name(k['land'])), 'europa': k['europa'], 'sprache': k['sprache'], 'sprache_name': dict(FEST['sprachen'][k['sprache']]),
            'url': k['url'], 'originaltitel': k['originaltitel'], **{x: k[x] for x in ('zeit_utc', 'zeit_berlin', 'uhr', 'datum', 'minuten_her', 'vor')},
            'thema': themen[0], 'themen': themen, 'motiv': dict(bild['motiv']), 'bildidee': dict(bild['bildidee']), 'ort': dict(land_name(k['land'])), 'ort_art': 'redaktion',
            'haeuser': len(zeilen), 'haeuser_europa': sum(b['europa'] for b in zeilen), 'berichte': zeilen, 'grundlage': 'original', 'bezahlt': bool(WAND.match(e['title']) or quelle_live(e).get('bezahlt') or re.search(r'faz\.net/(?:premium|pro)/|/plus/', e['url'])),
            'original': None, 'zitat': None, 'stuetzen': [], 'erste_hand': any(amtlich(b['quelle']) for b in zeilen if b['quelle'] in JE_HAUS), 'foto': None, 'nur_original': True}


def orte_der(D):
    """包里每一处放着新闻的地方。同一条新闻可能放了三处，每处都是一份。"""
    return [D['heute']['aufmacher'], *D['heute']['wichtig'], *D['heute']['zeitleiste'], *D['europa']['meldungen'], *(t['meldung'] for t in D['hitze']['top10'])]


def ohne_live(D):
    """当天那一包，不带每小时的标题。"""
    D = copy.deepcopy(D)
    D['europa']['meldungen'] = [m for m in D['europa']['meldungen'] if not m.get('nur_original')]
    return D


def stelle(D, jetzt):
    """把一包的「现在」拨到 jetzt：时间文字重写，欧洲重数。热度的数和「今天」有哪几条都不动，那是当天算好的。"""
    D['jetzt'] = jetzt_block(jetzt)
    for m in orte_der(D):
        for b in [m, *m['berichte']]:
            b.update(zeiten(H.zeit(b['zeit_utc']), jetzt))
    ab, E = jetzt - dt.timedelta(hours=48), D['europa']
    E['meldungen'] = neueste_zuerst(m for m in E['meldungen'] if H.zeit(m['zeit_utc']) >= ab)
    laender = laender_liste(E['meldungen'])
    E.update(von_utc=H.iso(ab), bis_utc=H.iso(jetzt), anzahl=len(E['meldungen']), neueste=E['meldungen'][0]['id'] if E['meldungen'] else None, laender=laender,
             ohne_quelle=[l for l in E['ohne_quelle'] if l not in {x['land'] for x in laender}])
    D['ui']['europa']['vorspann'] = vorspann(laender)
    alle = {m['id']: m for m in orte_der(D)}
    D['quellen'] = quellen_liste(alle.values())
    for t in D['hitze']['themen']:                                             # 过了两天、从欧洲那页下去的，别再从热度那页点过来
        t['ids'] = [i for i in t['ids'] if i in alle]
    return D


def mit_live(D, live, konto=None, jetzt=None):
    """把 live.json 里的欧洲标题并进当天的一包。返回 (新的一包, 放进去几条, {没放的原因: 几条})。D 不动。
    那条线停着、撤下了哪条，这里跟着没有：每次都从当天那一包重新并，不在上一次的结果上加。
    konto 是当天的记账：当天的人看过、决定不收的，不会从这里绕回来。"""
    D, weg = ohne_live(D), collections.Counter()
    if live.get('status') != 'live' or not live.get('items'):
        return stelle(D, H.zeit(D['jetzt']['zeit_utc'])), 0, weg
    jetzt = max(H.zeit(D['jetzt']['zeit_utc']), jetzt or H.zeit(live['generated_at_utc']))
    ab, alle = jetzt - dt.timedelta(hours=48), {m['id']: m for m in orte_der(D)}
    gesehen = set((konto or {}).get('gesehen', ())) | {kurz(x['url']) for m in alle.values() for x in m['berichte'] + m['stuetzen'] + ([m['original']] if m['original'] else [])}
    waage = 归组.Waage([b['originaltitel'] for m in alle.values() for b in m['berichte']] + [WAND.sub('', e['title']) for e in live['items']])
    da = [{'kern': 归组.beutel(b['originaltitel']), 'voll': 归组.beutel(b['originaltitel']), 'zeit': H.zeit(b['zeit_utc'])} for m in alle.values() for b in m['berichte']]
    je = collections.defaultdict(list)
    for e in live['items']:
        je[e.get('event') or e['id']].append(e)
    neu = []
    for es in je.values():
        if any(kurz(u) in gesehen for e in es for u in [e['url'], *(x['url'] for x in e.get('also_reported_by') or [])]):
            weg['当天已经看过'] += len(es)
            continue
        gut = sorted((e for e in es if quelle_live(e)['land'] in EUROPA and ab <= H.zeit(e['published_utc']) <= jetzt and e['lang'] in FEST['sprachen']), key=lambda e: e['published_utc'])
        weg['不是欧洲来源，或超过两天'] += len(es) - len(gut)
        if not gut:
            continue
        b = 归组.beutel(WAND.sub('', gut[0]['title']))
        probe = {'kern': b, 'voll': b, 'zeit': H.zeit(gut[0]['published_utc'])}
        if any((归组.aehnlich(probe, x, waage) or 0) >= GLEICH for x in da):
            weg['和已有的是同一件事'] += len(gut)
            continue
        neu.append(meldung_live(gut, jetzt))
    D['europa']['meldungen'] += neu
    return stelle(D, jetzt), len(neu), weg
