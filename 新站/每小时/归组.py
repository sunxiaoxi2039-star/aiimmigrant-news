#!/usr/bin/env python3
"""把说同一件事的报道先归成一堆，给会话看着改。只提候选，不下结论：对不对由答题的人定。

中、德、英、法、西之间也比。不用模型，只数词：
    拆词    去掉音标和虚词，拉丁字母的词只留头六个字母；中文切成两个字一组
    对齐    公司、人、常见的事（法院、收购、机器人……）几种语言归成同一个记号，不然中文和德文永远对不上
    分量    越少见的词越重，有多常见是从这份台账自己数出来的
    像几分  两条都有的词的分量 ÷ √(甲的分量 × 乙的分量)；标题比一遍，标题加导语再比一遍，取高的

宁可多提：漏掉一条，答题的人很难自己发现；多提一条，看一眼就能划掉。
"""
import collections, datetime as dt, functools, itertools, math, re, unicodedata

NOETIG = 0.20                           # 像到几分才提出来
JE_TAG = 0.02                           # 每隔一天，要求高几分
WEIT = dt.timedelta(days=4)             # 隔得比这还久，不当同一件事提
MINDEST = 8.0                           # 共有的词加起来至少这么重，只有一两个大路词的不算
ANTEIL = 0.20                           # 两堆并一堆：两边两两配对，至少几成够得上

STOPP = frozenset("""der die das den dem des ein eine einen einem einer eines und oder aber auch auf aus bei mit nach von vom zu zum zur im in am an als wie so sich es er sie wir ihr ist sind war wird werden
hat haben kann koennen will wollen soll sollen darf nicht kein keine nur noch schon mehr weniger fuer gegen ueber unter um durch ohne bis vor was wer wo warum wieso dass wenn dann jetzt nun neue neuer neues neuen
alle alles ihre ihren seine seinen sein diese dieser dieses diesen damit davon dabei laut wohl the a an and or but of to in on at for from with without by as is are was were be been it its this that these those
than then not no nor can could will would should may might has have had do does did how why what who when where which into over under about after before more most less new now up out off your you we our they their
he she his her i my me us if just says said say via per le la les un une du de et ou mais dans sur pour par avec sans est sont ete etre au aux ce cet cette ces qui que quoi dont ne pas plus se sa son ses
leur leurs il elle ils elles nous vous l d s n c qu el los las uno una unos unas y o pero en con sin para por es son ser fue ha han al del lo su sus como mas ki ai ia kis ais kuenstliche kuenstlicher kuenstlichen
intelligenz artificial intelligence artificielle inteligencia report reports reported according still here inside sagt sagen macht machen zeigt bleibt gibt geht kommt bericht berichte make makes made get gets go goes
first year years jahr jahre jahren heute gestern today yesterday using use used one two three all any some other way ways need needs want wants help helps like really much many own time day days week""".split())

# 公司、人、产品：各种写法 → 一个记号
NAMEN = {
    'openai': 'openai open-ai', 'altman': 'altman 奥特曼 奥尔特曼', 'google': 'google alphabet 谷歌', 'deepmind': 'deepmind', 'gemini': 'gemini', 'anthropic': 'anthropic', 'claude': 'claude', 'amodei': 'amodei 阿莫代伊 阿莫迪',
    'meta': 'meta', 'zuckerberg': 'zuckerberg 扎克伯格', 'microsoft': 'microsoft 微软', 'copilot': 'copilot', 'apple': 'apple 苹果', 'siri': 'siri', 'amazon': 'amazon 亚马逊', 'nvidia': 'nvidia 英伟达 辉达', 'huang': 'huang 黄仁勋',
    'musk': 'musk 马斯克', 'xai': 'xai grok', 'tesla': 'tesla 特斯拉', 'spacex': 'spacex', 'trump': 'trump 特朗普 川普', 'alibaba': 'alibaba 阿里巴巴 阿里', 'qwen': 'qwen 千问 通义', 'bytedance': 'bytedance 字节跳动 字节', 'doubao': 'doubao 豆包',
    'tencent': 'tencent 腾讯', 'baidu': 'baidu 百度', 'huawei': 'huawei 华为', 'deepseek': 'deepseek 深度求索', 'moonshot': 'moonshot kimi 月之暗面', 'zhipu': 'zhipu 智谱', 'minimax': 'minimax', 'xiaomi': 'xiaomi 小米', 'unitree': 'unitree 宇树',
    'tsmc': 'tsmc 台积电', 'asml': 'asml 阿斯麦', 'intel': 'intel 英特尔', 'amd': 'amd', 'samsung': 'samsung 三星', 'softbank': 'softbank 软银', 'mistral': 'mistral', 'perplexity': 'perplexity', 'sap': 'sap', 'siemens': 'siemens 西门子',
    'bosch': 'bosch 博世', 'bmw': 'bmw 宝马', 'vw': 'volkswagen vw 大众汽车', 'infineon': 'infineon 英飞凌', 'telekom': 'telekom 德国电信', 'zalando': 'zalando', 'spotify': 'spotify', 'reddit': 'reddit', 'tiktok': 'tiktok 抖音', 'github': 'github',
    'waymo': 'waymo', 'uber': 'uber 优步', 'pony': 'pony.ai 小马智行', 'didi': 'didi 滴滴', 'pwc': 'pwc 普华永道', 'epic': 'epicgames', 'midjourney': 'midjourney', 'cursor': 'cursor', 'devin': 'devin cognition', 'muse': 'muse muses', 'codex': 'codex',
}
_NAME = {w: '#' + k for k, ws in NAMEN.items() for w in ws.split()}
_NAME_ZH = sorted((w for w in _NAME if re.search('[\u4e00-\u9fff]', w)), key=len, reverse=True)
# 地方
LAENDER = [('#' + k, re.compile(r)) for k, r in {
    'usa': r'^usa$|^amerika|^americ|^etats$|^washington$|^pentagon$|^congress|美国|五角大楼|白宫|国会', 'china': r'^chin(?:a|as|e|ese|ois\w*)$|^chinesisch|^peking$|^beijing$|^shanghai$|中国|国产|上海|北京|深圳',
    'eu': r'^eu$|^ue$|^europ|^bruessel|^brussels$|^bruxelles$|欧盟|欧洲', 'uk': r'^uk$|^brit|^grossbrit|^england$|英国', 'deutschland': r'^deutsch|^german|^bundes|^allemagne$|^berlin|^muenchen$|^munich$|^hamburg$|德国|柏林|慕尼黑',
    'frankreich': r'^frankreich|^franzoes|^france$|^french$|^francais|^paris$|法国|巴黎', 'niederlande': r'^niederl(?:and|aend)|^netherl|^dutch$|荷兰', 'italien': r'^itali|^italy$|意大利', 'spanien': r'^spani|^spain$|^espa|西班牙', 'japan': r'^japan|^japon|日本',
    'korea': r'korea|^coree|韩国', 'singapur': r'^singap|新加坡', 'russland': r'^russ|俄罗斯', 'ukraine': r'^ukrain|乌克兰', 'iran': r'^iran|伊朗', 'israel': r'^israel|以色列', 'indien': r'^indi(?:a|en|an|sch\w*)$|印度',
}.items()]
# 同一个意思，几种语言归成一个。写的是折成小写、去掉音标以后的样子
WURZELN = [('@' + k, re.compile(r)) for k, r in {
    'kauf': r'^(?:auf|zu)?kauf(?:t|en|te)?$|uebernahme|uebernehm|uebernimmt|^buy(?:s|ing|out)?$|^acqui[rs]|takeover|^rach[ea]t|收购|并购', 'mrd': r'^milliarden?$|^mrd$|^bn$|^billions?$|亿', 'mio': r'^millionen?$|^millions?$|^mio$',
    'geld': r'^fund(?:s|ing|raise|ed)$|finanzierung|^rais(?:es?|ing)$|^levee?$|^invest(?!ig)|融资|投资', 'klage': r'klage(?!nfurt)|^klagt|^sue[sd]?$|^suing$|^lawsuits?$|^plaintes?$|起诉|诉讼|状告', 'gericht': r'gericht(?!et)|^richter|^urteil(?!sv)|^courts?$|^judges?$|^ruling$|^tribuna|法院|法官',
    'verbot': r'verbot|^verbiet|^untersag|^ban(?:s|ned|ning)?$|^interdi[crt]|禁止|禁令|禁售|封禁', 'stopp': r'^(?:ge)?stop(?![fw])|^halt(?:s|ed)?$|^paus|^arret|^suspen|^shut(?:s|down)?$|叫停|暂停|停止', 'behoerde': r'behoerde|^agenc(?:y|ies)$|^regulators?$|^agence$|监管|专属机构|机构',
    'gesetz': r'gesetz(?!t)|^laws?$|^act$|^lois?$|^verordnung|^legislat|^bill$|法案|法律', 'export': r'export|^ausfuhr|出口', 'pruefen': r'^prueft?$|^untersuch|^ermittl|^prob(?:e|es|ing)$|^investig|^enquet|调查|审查', 'strafe': r'strafe$|^bussgeld|^fine[ds]?$|^amendes?$|罚款|罚',
    'vertrag': r'abkommen|^vertrag|vereinbar|^deals?$|^agree|^accords?$|partnerschaft|^partner|^kooper|^cooperat|合作|协议', 'forscher': r'forsch(?:er|ung|en)|^wissenschaft|^research|^scientists?$|^chercheu|研究者|研究员|科学家', 'studie': r'studien?$|^stud(?:y|ies)$|^etudes?$|^papers?$|论文|研究', 'mathe': r'^math|数学',
    'rz': r'rechenzentr|datenzentr|^datacent|数据中心|智算中心', 'chip': r'chip|halbleiter|^semi(?:con|cond)|^puces?$|芯片|半导体', 'roboter': r'^robot(?!axi)|^humanoid|机器人|具身', 'robotaxi': r'^robo-?taxi|^robotaxi|无人出租车|自动驾驶出租车', 'autonom': r'^autonom|^selbstfahr|^fahrerlos|^driverless|自动驾驶|无人驾驶',
    'drohne': r'drohne|^drones?$|无人机', 'agent': r'^agent(?:s|en|es)?$|^agentisch|^agentic|智能体|代理', 'modell': r'modelle?n?$|^models?$|^modeles?$|模型', 'suche': r'^suche$|^search|^suchmaschin|搜索', 'werbung': r'^werbung$|^werbe|^anzeigen$|^ads?$|^advert|广告',
    'brille': r'brillen?$|glasses$|^lunettes$|眼镜', 'spiel': r'(?<!bei)spiele?n?$|^games?$|^gaming$|^jeux?$|游戏', 'musik': r'musik|^music|^musique|^songs?$|^chansons?$|音乐|歌曲', 'video': r'^videos?$|视频', 'urheber': r'urheberrecht|^copyright|^auteurs?$|版权|著作权',
    'hack': r'hack|angriff|^attack|^breach|geknackt|^crack|^cyberatta|攻击|黑客|入侵', 'cyber': r'^cyber|网络安全', 'luecke': r'luecken?$|^schwachstell|^vulnerab|漏洞', 'sicher': r'sicherheit|^safety$|^security$|^securite$|安全', 'daten': r'^daten$|^data$|^donnees$|数据', 'privat': r'datenschutz|^privacy$|^privatspha|隐私',
    'gefahr': r'gefahr|(?<!un)gefaehr|^risi[ck]|^riski|^dangers?$|^dangerous$|^threat|风险|危险', 'warn': r'^warn|^gewarnt$|^alert|^avert|警告|预警|警报', 'kontrolle': r'kontroll|^controls?$|^controle|失控|管控', 'entlass': r'^entlass|^entlaess|stellenabbau|^layoffs?$|^licenci|裁员', 'chef': r'^ceo$|^chefs?$|^boss$|^patron$|老板|掌门',
    'nachfolge': r'nachfolg|^success(?:or|ion)|^notfall|^interim$|接班|继任', 'entwickler': r'entwickler|^developers?$|^developpeurs?$|^coders?$|程序员|开发者', 'schule': r'schulen?$|^schools?$|^ecoles?$|^schueler|学校|学生', 'arzt': r'^aerzt|^arzt|^doctors?$|^physicians?$|^medecins?$|医生', 'wirkstoff': r'wirkstoff|^drugs?$|^medicament|新药|药物',
    'test': r'^tests?$|^testet$|^testen$|^testing$|^trials?$|^testfahr|测试|试点', 'open': r'^open-?sourc|^opensource|^quelloffen|开源', 'selbst': r'^self-?improv|^rekursiv|^recursiv|自我改进|自我进化|^rsi$', 'papst': r'^papst|^pope$|教皇', 'hochzeit': r'^hochzeit|^wedding$|婚礼', 'abstimmung': r'^wahl(?:en|kampf)?$|^elections?$|选举',
    'umsatz': r'umsatz|^revenues?$|营收|收入', 'gewinn': r'^gewinne?$|^profits?$|利润', 'boerse': r'^boerse|^ipo$|^bourse$|上市', 'preis': r'^preise?n?$|^prices?$|^pricing$|价格|涨价|降价', 'neu': r'^launch|^unveil|^releas|^introduc|^announc|^debut|vorgestellt|^vorstell|veroeffentlich|^praesentier|发布|推出|上线|亮相',
}.items()]
_ZH_REGELN = [(k, re.compile('|'.join(x for x in r.pattern.split('|') if re.search('[\u4e00-\u9fff]', x)))) for k, r in LAENDER + WURZELN if re.search('[\u4e00-\u9fff]', r.pattern)]


def falten(t):
    t = t.lower().replace('ß', 'ss').replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue')
    t = ''.join(c for c in unicodedata.normalize('NFKD', t) if not unicodedata.combining(c))
    t = re.sub(r"['’`](?:s|t|re|ve|ll|d|m)?\b", ' ', t)
    t = re.sub(r'\bdata[ -]cent(?:er|re)', 'datacenter', re.sub(r'\b(open|robo|self|chat)[ -](ai|taxis?|source|bots?|improv\w*)\b', r'\1\2', t))
    t = t.translate({0x2010: '-', 0x2011: '-', 0x2012: '-', 0x2013: '-'})
    # 型号连成一个词：GPT-Ada、GPT-6.2、EIM-1、Claude Opus 5.6、Gemini Helium
    t = re.sub(r'\b(gpt|eim|intellect|llama|qwen|kimi|glm|grok|phi|gemma|sora|veo|o)-(\w+(?:\.\d+)?)', r'\1\2', t)
    t = re.sub(r'\b(claude|gemini|qwen|kimi|grok|llama|gemma|mistral|deepseek)[ -]?(?:(?:opus|sonnet|haiku|fable)[ -]?)?v?(\d+(?:\.\d+)?)\b', r'\1 \1\2', t)
    return re.sub(r'\bgemini ([a-z]{4,})\b', r'gemini gem\1', t)


@functools.lru_cache(60000)
def _latein(w):
    if w[0].isdigit():
        return (w.replace(',', '.'),)
    if w in STOPP or len(w) < 2:
        return ()
    if w in _NAME or w.rstrip('s') in _NAME:
        return (_NAME.get(w) or _NAME[w.rstrip('s')],)
    return tuple(k for k, r in LAENDER if r.search(w)) or tuple(k for k, r in WURZELN if r.search(w)) or (w[:6],)


@functools.lru_cache(20000)
def beutel(text):
    """一段话 → 一袋记号。"""
    t = falten(text)
    aus = {x for w in re.findall(r'[a-z]*\d+(?:[.,]\d+)*[a-z]*|[a-z][a-z0-9]*', t) for x in _latein(w)}
    for lauf in re.findall('[\u4e00-\u9fff]{2,}', t):
        for w in _NAME_ZH:
            if w in lauf:
                aus.add(_NAME[w])
                lauf = lauf.replace(w, ' ')
        treffer = [(k, m.span()) for k, r in _ZH_REGELN for m in r.finditer(lauf)]
        aus.update(k for k, _ in treffer)
        for a, b in {s for _, s in treffer}:
            lauf = lauf[:a] + ' ' * (b - a) + lauf[b:]
        for stueck in lauf.split():
            aus.update(stueck[n:n + 2] for n in range(len(stueck) - 1))
    return frozenset(aus)


class Waage:
    """每个记号多重：台账里越少见越重。"""
    def __init__(self, texte):
        self.n, self.z = 0, collections.Counter()
        for t in texte:
            self.n += 1
            self.z.update(beutel(t))

    def gewicht(self, k):
        g = math.log((self.n + 1) / (self.z.get(k, 0) + 0.7))
        if '\u4e00' <= k[0] <= '\u9fff':
            return g * 0.4                              # 两字一组，一个词会切出好几组
        return min(g, 4.5) if k[0] in '#@' else min(g, 2.5) if re.fullmatch(r'\d\d?(?:\.\d)?', k) else min(g, 7.0)

    def summe(self, ks):
        return sum(map(self.gewicht, ks))


def aehnlich(a, b, waage):
    """两条像几分：超出要求多少。a、b 是 {'titel','lead','zeit','kern','voll'}；None 是不够格。"""
    abstand = abs(a['zeit'] - b['zeit'])
    if abstand > WEIT:
        return None
    noetig = NOETIG + JE_TAG * (abstand / dt.timedelta(days=1))
    wert, gemein = 0, 0
    for feld in ('kern', 'voll'):
        x, y = a[feld], b[feld]
        if not x or not y:
            continue
        g = waage.summe(x & y)
        gemein = max(gemein, g)
        wert = max(wert, g / math.sqrt(max(8, waage.summe(x)) * max(8, waage.summe(y))) * (1 if feld == 'kern' else 1.15))
    return wert - noetig if gemein >= MINDEST and wert >= noetig else None


def kerne(b):
    """给 {'titel','lead','zeit'} 添上比对要用的两袋记号。"""
    b['kern'] = beutel(b['titel'])
    b['voll'] = beutel(b['titel'] + ' ' + b['lead'][:260]) if b.get('lead') else b['kern']
    return b


def gruppen(ber, waage):
    """[{'titel','lead','zeit'}] → [[下标]…]，只给两条以上的堆。从最像的一对并起。"""
    for b in ber:
        kerne(b)
    kanten = sorted(((m, i, j) for i, j in itertools.combinations(range(len(ber)), 2) if (m := aehnlich(ber[i], ber[j], waage)) is not None), key=lambda x: (-x[0], x[1], x[2]))
    nah = {(i, j) for _, i, j in kanten}
    haufen, wo = {n: [n] for n in range(len(ber))}, list(range(len(ber)))
    for _, i, j in kanten:
        x, y = wo[i], wo[j]
        if x == y:
            continue
        treffer = sum((min(p, q), max(p, q)) in nah for p in haufen[x] for q in haufen[y])
        if treffer >= ANTEIL * len(haufen[x]) * len(haufen[y]):
            a, z = min(x, y), max(x, y)
            haufen[a] += haufen.pop(z)
            for n in haufen[a]:
                wo[n] = a
    return [sorted(h) for h in haufen.values() if len(h) > 1]
