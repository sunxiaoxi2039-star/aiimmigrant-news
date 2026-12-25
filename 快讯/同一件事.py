#!/usr/bin/env python3
# 同一件事 —— 两条标题说的是不是同一件事。德、英、法、西之间也比。不用模型，只数词
#
#   拆词    去掉音标和虚词，每个词只留头五个字母（täuscht 和 täuschen 算一个）；几种语言里同一个意思的归成一个（Gericht＝court＝tribunal）；
#           产品、老板归到公司名下
#   分量    越少见的词越重。平时有多常见，是从仓里自己的几千条新闻里数出来的，存在 词频.json。标题里天天用的「说、要、据报道」不算数；
#           产品名有个上限：同一样产品，天天有不同的事
#   像几分  两条都有的词的分量 ÷ √(甲的分量 × 乙的分量)，从 0 到 1。两条都留着导语里的词的，连导语再算一遍，取高的
#   够不够  说的是同一家公司的，要求低一点，同一个国家的低半点；隔得越久，要求越高
#   一票否  两条都点了公司，却没有一家相同（Google 出新模型、Meta 出新模型）；都点了国家，也没有一个相同；都写了版本号，却没有一个相同；
#           几乎一个字不差，只在同一个位置上换了名字或者数字（Zalando 换成 Otto，40 家换成 50 家）
#
# 几个数是照着四批真标题调的（2026 年 9 月、10 月、12 月，一共 1401 条，哪些是同一件事逐条标过）：同一种语言里多挂的 246 条认出 189 条，并错 4 处。
#   python3 快讯/同一件事.py            从 data/精选库.json 重新数一遍 词频.json（改过下面的词表以后要重数）
import collections, difflib, functools, itertools, json, math, os, re, sys, unicodedata
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "引擎"))
from 共用 import versions_of
from 去重器 import _need as need_of

TABLE = os.path.join(HERE, "词频.json")
NEED = 0.34                 # 要像到几分才算同一件事
SAME_FIRM, SAME_LAND = 0.10, 0.06      # 说的是同一家公司、同一个国家，要求低几分
PER_DAY = 0.08              # 每隔一天，要求高几分
LEAD = 0.72                 # 连导语一起比的，要求打几折（词多了，像的那几分会被摊薄）
LEAST = 9                   # 共有的词加起来至少这么重：「美国」加「监管」这样两个大路词不够
SHARE = 0.25                # 两堆要并成一堆，两边两两配对，至少几成够得上。免得一条擦边的把两件事串在一起
FAR = timedelta(hours=48)   # 隔得比这还久的，不算同一件事

_STOP = frozenset("""der die das den dem des ein eine einen einem einer eines und oder aber auch auf aus bei mit nach von vom zu zum zur im in am an als wie so sich es er sie wir ihr ist sind war wird werden
hat haben kann koennen will wollen soll sollen darf nicht kein keine nur noch schon mehr weniger fuer gegen ueber unter um durch ohne bis vor was wer wo warum wieso dass wenn dann jetzt nun neue neuer neues neuen
alle alles ihre ihren seine seinen sein diese dieser dieses diesen damit davon dabei laut wohl the a an and or but of to in on at for from with without by as is are was were be been it its this that these those
than then not no nor can could will would should may might has have had do does did how why what who when where which into over under about after before more most less new now up out off your you we our they their
he she his her i my me us if just says said say via per le la les un une des du de et ou mais dans sur pour par avec sans est sont ete etre a au aux ce cet cette ces qui que quoi dont ne pas plus se sa son ses
leur leurs il elle ils elles nous vous l d s n c qu el los las uno una unos unas y o pero en con sin para por es son ser fue ha han al del lo su sus como mas
premier premiere fois avoir etait comme quel quelle entre contre apres avant tout tous toute toutes aussi encore bien fait faire font selon depuis chez peut peuvent doit doivent veut veulent va vont alors donc car
si sous vers autre autres meme memes jamais toujours plusieurs beaucoup moins tres deja quand sobre hasta desde cuando donde todo todos toda todas muy tambien ya hacer hace puede pueden quiere quieren asi cada otro otra
please bitte ki ai ia kis ais kuenstliche kuenstlicher kuenstlichen intelligenz artificial intelligence artificielle inteligencia
tell tells told ask asks asked call calls called want wants wanted get gets getting got make makes making made take takes taking put puts give gives gave go goes going come comes see sees show shows try tries tried
report reports reported reportedly according almost enough still really another here inside
sagt sagen steht stehen gibt geben geht gehen kommt kommen macht machen zeigt zeigen bleibt bleiben laesst lassen bekommt droht trotz erstmals offenbar angeblich vermutlich bericht berichte berichtet medienbericht
montag dienstag mittwoch donnerstag freitag samstag sonntag annonce annoncent affirme estime dit dice dicen anuncia""".split())

# 公司：名下的产品、老板也算它的。带 + 的，自己另外也算一个词；天天见的旗舰产品名不另算，不然同一家公司的什么事都显得像
FIRMS = {
    "openai": "gpt altman +chatgpt +codex +sora", "google": "alphabet deepmind gemini pichai +waymo +youtube", "anthropic": "claude amodei", "meta": "facebook zuckerberg +instagram +whatsapp +muse +muses +llama",
    "microsoft": "nadella +copilot +azure", "apple": "+siri +iphone +iphones", "amazon": "aws bezos +alexa", "nvidia": "huang", "musk": "+grok +xai +tesla +spacex", "alibaba": "+qwen", "bytedance": "+tiktok",
    "moonshot": "kimi", "mozilla": "+firefox", "vw": "volkswagen +audi +cariad +porsche", "huggingface": "", "tsmc": "", "asml": "", "ibm": "", "sap": "", "bmw": "", "amd": "", "intel": "", "qualcomm": "",
    "broadcom": "", "micron": "", "hynix": "", "samsung": "", "sony": "", "huawei": "", "baidu": "", "tencent": "", "deepseek": "", "foxconn": "", "softbank": "", "mistral": "", "deepl": "", "helsing": "",
    "elevenlabs": "", "synthesia": "", "lovable": "", "parloa": "", "siemens": "", "bosch": "", "infineon": "", "telekom": "", "mercedes": "", "airbus": "", "spotify": "", "zalando": "", "klarna": "",
    "perplexity": "", "cloudflare": "", "salesforce": "", "oracle": "", "palantir": "", "databricks": "", "coreweave": "", "nebius": "", "nscale": "", "cerebras": "", "adobe": "", "canva": "", "figma": "",
    "shopify": "", "stripe": "", "uber": "", "netflix": "", "disney": "", "reddit": "", "wikipedia": "wikimedia", "github": "",
}
_FIRM = {w.strip("+"): ("#" + firm, *([w[1:]] if w[0] == "+" else ())) for firm, more in FIRMS.items() for w in (firm, *more.split())}
_WARES = frozenset(x for t in _FIRM.values() for x in t[1:])
# 国家和欧盟
LANDS = [("#" + k, re.compile(rule)) for k, rule in {
    "usa": r"^usa$|^amerika|^americ|^etats$|^washington$|^trump|^pentagon$|^congress", "china": r"^chin(?:a|as|e|ese|ois\w*)$|^chinesisch|^peking$|^beijing$|^shanghai$", "eu": r"^eu$|^ue$|^europ|^bruessel|^brussels$|^bruxelles$",
    "uno": r"^uno$|^onu$", "uk": r"^uk$|^brit|^grossbrit|^england$|^royaume$", "deutschland": r"^deutsch|^german|^bundes|^allemagne$|^berlin|^bayern$|^muenchen$|^munich$|^hamburg$", "oesterreich": r"^oesterreich|^austria", "schweiz": r"^schweiz|^swiss$|^switzerland$|^suisse$",
    "frankreich": r"^frankreich|^franzoes|^france$|^french$|^francais|^paris$", "niederlande": r"^niederl(?:and|aend)|^netherl|^dutch$|^bas$", "spanien": r"^spani|^spain$|^espa", "italien": r"^itali|^italy$", "indien": r"^indi(?:a|en|an|sch\w*)$",
    "japan": r"^japan|^japon", "korea": r"korea|^coree", "russland": r"^russ", "ukraine": r"^ukrain", "kanada": r"^[ck]anad", "australien": r"^austral", "singapur": r"^singap", "kalifornien": r"^[ck]aliforn|^newsom",
}.items()]
# 同一个意思的词，几种语言归成一个；德语长词里带着的也认（Exportverbot＝出口＋禁）。写的是折成小写、去掉音标以后的样子
ROOTS = [("@" + k, re.compile(rule)) for k, rule in {
    "kauf": r"^(?:auf|zu)?kauf(?:t|en|te)?$|^gekauft$|uebernahme|uebernehm|uebernimmt|uebernommen|^erw(?:irbt|erben|orben)|^buy(?:s|ing|out)?$|^bought$|^acqui[rs]|takeover|^purchas|^rach[ea]t|^compra",
    "verkauf": r"^verkauf|^sell(?:s|ing)?$|^sold$|^sales?$|^vend(?:re|u|s)$|^ventes?$|^venta",
    "mrd": r"^milliarden?|^mrd$|^bn$|^billions?$|^milliards?$", "mio": r"^millionen|^million$|^mio$|^millions$", "prozent": r"^prozent$|^percent$|^pourcent$",
    "geld": r"^fund(?:s|ing|raise|ed)$|finanzierung|^raises?$|^raising$|^levee?$|^invest(?!ig)|^series$|^seed$|^round$|^runde$", "wert": r"^valuation|bewertung|^bewertet$|^valued$|^valorisation",
    "umsatz": r"umsatz|^revenues?$|^erloes", "gewinn": r"^gewinne?$|^profits?$|^benefices$", "boerse": r"^boerse|^ipo$|^bourse$|^listing$", "aktie": r"^aktien?$|^shares?$|^stocks?$", "preis": r"^preise?n?$|^prices?$|^pricing$|^prix$|^precio",
    "gruender": r"gruender|^founders?$|^cofounder|^fondat", "startup": r"^startups?$", "firma": r"firmen?$|unternehmen$|konzerne?n?$|^compan(?:y|ies)$|^entreprises?$|^empresas?$",
    "klage": r"klage(?!nfurt)|klagt|^sue[sd]?$|^suing$|^lawsuits?$|^plaintes?$|^poursui|^demandas?$", "gericht": r"gericht(?!et)|^richter|^urteil(?!sv)|^courts?$|^judges?$|^ruling$|^tribuna|^juges?$", "verbot": r"verbot|^verbiet|^untersag|^ban(?:s|ned|ning)?$|^interdi[crt]|^prohib",
    "stopp": r"^(?:ge)?stop(?![fw])|^halt(?:s|ed)?$|^abbruch|^abgebrochen$|^bricht$|^paus(?!ch)|^beende|^arret|^suspen|^shut(?:s|down)?$|^abgeschaltet$|^schaltet$|^abschalt", "behoerde": r"behoerde|^agenc(?:y|ies)$|^regulators?$|^aufsicht|^agence$",
    "regel": r"^regulier|^regulat|^regle|^regeln?$|^rules?$|^regelwerk|^regul", "gesetz": r"gesetz(?!t)|^laws?$|^act$|^lois?$|^verordnung|^legislat|^ley$|^bill$", "strenger": r"verschaerf|^tighten|^durci|^restrict|^restreind|^einschraenk|^beschraenk|^crackdown$|^curbs?$",
    "locker": r"^locker|^gelockert|^loosen|^eas(?:es|ing)$|^assoupli", "export": r"export|^ausfuhr", "zoll": r"^zoelle?n?$|^strafzoell|^tariffs?$|^douan", "pruefen": r"^prueft?$|^pruefen$|^untersuch|^ermittl|^prob(?:e|es|ing)$|^investig|^enquet|^examin",
    "anklage": r"^anklag|^angeklagt|^indict|^charg(?:es|ed)$|^inculp", "strafe": r"strafe$|^bussgeld|^fined?$|^fines$|^amendes?$|^penalt|^multas?$", "wettbewerb": r"kartell|wettbewerb|^antitrust|^competition$|^concurrence$",
    "vertrag": r"abkommen|^vertrag|^vertraege|vereinbar|^deals?$|^agree|^contracts?$|^accords?$|^contrats?$|^acuerdo|partnerschaft|^partner|^kooper|^cooperat", "regierung": r"regierung|^governments?$|^gouvernement|^gobierno$", "minister": r"minister|^ministre",
    "praesident": r"^praesident|^president", "parlament": r"parlament|^parliament|^kongress$|^congress|^senat|^bundestag", "wahl": r"^wahl(?:en|kampf)?$|landtagswahl|bundestagswahl|^elections?$|^elector",
    "forscher": r"forsch(?:er|ung|en)|^wissenschaft|^research|^scientists?$|^chercheu|^investigador", "studie": r"studien?$|^stud(?:y|ies)$|^etudes?$|^papers?$|^estudio", "mathe": r"^math", "physik": r"^physi", "biologie": r"^biolog|^biotech|^biolab", "labor": r"^labor|^labs?$|^biolab", "arbeit": r"^arbeit(?:s|en|skraft)?$",
    "atom": r"^atom|^nukle|^nuclea", "kosmos": r"^weltraum|^space$|^espace$|^satellit|^orbit|^raumfahrt", "energie": r"^strom|^energi|^energy$|^electri|^power$", "wasser": r"^wasser|^water$|^eau$", "klima": r"^klima|^climat",
    "rz": r"rechenzentr|datenzentr|^datacent", "chip": r"chip|halbleiter|^semi(?:con|cond)|^puces?$", "server": r"^server", "roboter": r"^robot|^humanoid", "robotaxi": r"^robo-?taxi", "autonom": r"^autonom|^selbstfahr|^fahrerlos|^driverless|^self$", "auto": r"^autos?$|^cars?$|^voitures?$|^fahrzeuge?n?$|^vehicles?$",
    "drohne": r"drohne|^drones?$", "waffe": r"waffe|^weapon|^armes$", "krieg": r"^krieg(?!en$)|^wars?$|^guerre$", "militaer": r"militaer|^militr|^militar|armee|^army$|streitkraeft|^armed$|^bundeswehr", "schiff": r"^schiff|^ships?$|^navires?$", "flug": r"flugsicherung|flugaufsicht|luftfahrt|^flights?$|^aviation$|^airlines?$|^airports?$|^flugzeug",
    "agent": r"^agent(?:s|en|es)?$|^agentisch|^agentic", "modell": r"modelle?n?$|^models?$|^modeles?$|^modelos?$", "sprache": r"^sprachen?$|^languages?$|^langues?$", "stimme": r"^stimme|^voices?$|^voix$|^sprachmod", "uebersetz": r"uebersetz|^translat|^traduct|^traduc", "bild": r"^bilde?r?n?$|^images?$|^photos?$|^fotos?$|^pictures?$",
    "suche": r"^suche$|^search$|^recherche$|^suchmaschin", "werbung": r"^werbung$|^werbe|^anzeigen$|^ads$|^advert|^publicit", "brille": r"brillen?$|glasses$|^lunettes$", "handy": r"smartphone|^handys?$|^phones?$", "spiel": r"(?<!bei)spiele?n?$|^games?$|^gaming$|^jeux?$", "musik": r"musik|^music|^musique", "film": r"^film|^movies?$|^kino", "buch": r"^buecher|^buch$|^books?$|^livres?$",
    "neu": r"^launch|^unveil|^releas|^introduc|^announc|^debut|^roll(?:s|ed|ing)?$|vorgestellt|^vorstell|veroeffentlich|^startet$|^praesentier|^devoil|^lance(?:nt|r)?$|^lanza|^presenta$",
    "training": r"training$|^train(?:s|ed|ing)?$|^trainier|^entrain", "urheber": r"urheberrecht|^copyright|^auteurs?$", "diebstahl": r"diebstahl|^thefts?$|^stehl|^stiehlt$|^gestohlen$|^steal(?:s|ing)?$|^stolen$|^vol$|^klau(?:t|en)$|^geklaut$", "daten": r"^daten$|^data$|^donnees$|^datos$", "privat": r"datenschutz|^privacy$|^privatspha|^confidential",
    "hack": r"hack|angriff|^attack|^breach|geknackt|^knack|^crack|^cyberatta|^piratage", "luecke": r"luecken?$|^schwachstell|^vulnerab|^flaws?$|^faille", "sicher": r"sicherheit|^safety$|^security$|^securite$|^seguridad$|^sicher(?:e|er|en)?$", "betrug": r"betrug|betrueg|^fraud|^scams?$|^arnaque|^estafa", "falsch": r"^faelsch|^gefaelscht|^fakes?$|^faux$|^falso",
    "taeusch": r"^ge?taeuscht?|^taeusch|^luegen?$|^luegt$|^hintergeh|^decei|^decept|^lies$|^lying$|^cheat|^trick|^tromp|^ment(?:ent|ir)|^mensonge|^schummel", "halluzin": r"hallu[cz]in", "geheim": r"^geheim|^heimlich|^secre(?:ts?|cy|tly)$|^verborgen|^hid(?:den|e|es|ing)?$|^versteck|^covert", "leck": r"^leaks?$|^leaked$|^durchgesickert$|^fuites?$|datenleck|datenpanne",
    "gefahr": r"gefahr|(?<!un)gefaehr|^risi[ck]|^riski|^dangers?$|^dangerous$|^threat|^bedroh|^risques?$|^menace|^riesgo", "warn": r"^warn|^gewarnt$|^alert|^avert", "kontrolle": r"kontroll|^controls?$|^controle", "schutz": r"schutz$|schutzmassnahm|^safeguards?$|^protection",
    "mitarbeiter": r"^mitarbeite|^beschaeftigte|^angestellte|^employees?$|^staff$|^workers?$|^salaries$", "job": r"^jobs?$|arbeitsplaetze?|^emplois?$|^empleo", "entlass": r"^entlass|^entlaess|stellenabbau|^layoffs?$|^licenci|^despid", "gehalt": r"^gehaelter|^gehalt(?!en)|^loehne|^lohn(?!t)|^verdien|^salar(?:y|ies)$|^wages?$|^earn(?:s|ing)?$",
    "nachfolge": r"nachfolg|^success(?:or|ion)", "chefin": r"^ceo$|^chefs?$|^boss$|^patron$|^chief$", "entwickler": r"entwickler|^developers?$|^developpeurs?$|^coders?$|programmierer", "nutzer": r"^nutzer|^users?$|^utilisateurs?$|^usuarios?$", "kunde": r"^kunden?$|^customers?$|^clients?$",
    "student": r"^student|^studier|^absolvent|^graduat|^etudiant|^grads?$", "schule": r"schulen?$|^schools?$|^ecoles?$|^schueler|^pupils?$|^lehrer|^teachers?$", "kind": r"^kinder|^kindern$|^child|^kids?$|^enfants?$|minderjaehrig|^minors?$|^teens?$|^teenager|jugendlich|^mineurs?$", "arzt": r"^aerzt|^arzt|^doctors?$|^physicians?$|^medecins?$|^medic|^medizin", "krebs": r"^krebs|^cancer",
    "polizei": r"polizei|^police$|^policia", "tod": r"^tod$|^tote?n?$|^toetet|^dead$|^deaths?$|^died$|^kill(?:s|ed|ing)?$|^morts?$|^suizid|^selbstmord|^suicide", "experiment": r"^experiment|^versuche?$", "test": r"^tests?$|^testet$|^testen$|^testing$|^tested$|^trials?$|^erprob|^essais?$|^testfahr",
    "verlag": r"^verlag(?!er)|^publishers?$|^editeurs?$|^zeitung|^newspapers?$", "kuenstler": r"^kuenstler|^artists?$|^artistes?$", "koenig": r"^koenig|^kings?$", "wasserzeichen": r"^wasserzeich|^watermark", "quelloffen": r"^open-?source|^opensource|^quelloffen",
}.items()]

_DIGIT = {w: str(n) for n, ws in enumerate(("zwei two deux dos", "drei three trois tres", "vier four quatre cuatro", "fuenf five cinq cinco", "sechs six seis", "sieben seven sept siete", "acht eight huit ocho",
                                            "neun nine neuf nueve", "zehn ten dix diez"), 2) for w in ws.split()}
_MONEY = re.compile(r"([\d.,]+)\s?(bn|b|m)\b")              # $18M、4bn
_BIG = {"bn": "billion", "b": "billion", "m": "million"}
_VERSION = re.compile(r"\d\d?(?:\.\d)?$")                  # 3.8、27：同一家的好几个产品都挂着同一个版本号，分量封顶
_SHORT = re.compile(r"\bU\.?([SNK])\b\.?(?![a-z])")      # 大写的 US、UN、UK：小写以后和「我们」、法语的「一个」分不开


def fold(text):
    """小写，去音标；所有格、缩读的尾巴去掉；U.S. 和 US、分开写和连着写的几个常用词，写成一样。"""
    t = _SHORT.sub(lambda m: {"S": "usa", "N": "uno", "K": "uk"}[m.group(1)], text).lower().replace("ß", "ss").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    t = re.sub(r"['’`](?:s|t|re|ve|ll|d|m)?\b", " ", t)
    t = re.sub(r"\bdata[ -]cent(?:er|re)", "datacenter", re.sub(r"\b(hugging|smart|deep|robo|open|chat|kill|start)[ -](face|home|fakes?|taxis?|source|ai|bots?|switch|ups?)\b", r"\1\2", t))
    t = re.sub(r"\b(?:united nations|vereinten? nationen|nations unies|naciones unidas)\b", "uno", t)
    t = re.sub(r"\bwhite house\b|\bweisse[ns]? haus\b|\bmaison[ -]blanche\b|\bcasa blanca\b", "washington", t)
    return re.sub(r"\b(?:selbstfahrende|fahrerlose|autonome|driverless|self-driving|autonomous)[nrs]? taxis?", "robotaxis", t)


@functools.lru_cache(20000)
def norm(word, lang):
    """一个词 → 它的记号，可能有几个（Exportverbot），也可能一个都没有（虚词）。"""
    if word[0].isdigit():
        return (word.replace(",", "."),)
    if word in _STOP or len(word) < 2:
        return ()
    if word in _DIGIT:
        return (_DIGIT[word],)
    firm = _FIRM.get(word) or word[-1] == "s" and _FIRM.get(word[:-1])
    if firm:
        return firm
    land = tuple(k for k, rule in LANDS if rule.search(word))
    if land:
        return land
    if lang == "de" and re.match(r"billion(?:en)?$", word) or lang == "en" and re.match(r"trillions?$", word):
        return ("@bio",)
    return tuple(k for k, rule in ROOTS if rule.search(word)) or (word[:5],)


def bag(text, lang):
    """一句话 → 一袋记号。"""
    t = fold(text)
    if lang == "en":                                        # labor 在英语里是劳动，在德语里是实验室
        t = re.sub(r"\blabou?r\b", "arbeit", _MONEY.sub(lambda m: f"{m.group(1)} {_BIG[m.group(2)]}", t))
    return frozenset(x for w in re.findall(r"\d+(?:[.,]\d+)*|[a-z][a-z0-9]*", t) for x in norm(w, lang))


def load():
    """词频表：(一共数了几条, {记号: 在几条里出现过})。"""
    try:
        with open(TABLE, encoding="utf-8") as f:
            d = json.load(f)
        return d["n"], {w: int(n) for n, ws in d["words"].items() for w in ws.split()}
    except (OSError, ValueError, KeyError):
        return 1000, {}


N, SEEN = load()


@functools.lru_cache(50000)
def rare(token):
    """一个记号的分量：平时越少见越重，从 0 到 8 左右。"""
    w = math.log((N + 1) / (SEEN.get(token, 1) + 0.5))
    return min(w, 5) if _VERSION.match(token) else min(w, 3) if token in _WARES else w      # 同一样产品天天有不同的事


def weigh(tokens):
    return sum(map(rare, tokens))


class Head:
    """一条标题，拆好、称好。more：导语里的词。"""
    __slots__ = ("title", "lang", "pub", "bag", "all", "who", "firms", "own", "full", "vers")

    def __init__(self, title, lang, pub, more=()):
        self.title, self.lang, self.pub, self.bag = title, lang, pub, bag(title, lang)
        self.all = self.bag | frozenset(more) if more else None
        self.who = frozenset(t for t in self.bag if t[0] == "#")
        self.firms = frozenset(t for t in self.who if t[1:] in FIRMS)
        self.own, self.full = weigh(self.bag), weigh(self.all or ())
        self.vers = versions_of(title)


def renamed(a, b):
    """几乎一个字不差，只换了一个名字、一个数字：那是两件事。"""
    return difflib.SequenceMatcher(None, a.lower().split(), b.lower().split(), autojunk=False).ratio() >= 0.6 and need_of(a, b, 0) == 2


def margin(a, b):
    """够不够算同一件事：超出要求几分。负的是不够，None 是一票否。"""
    gap = abs(a.pub - b.pub)
    if gap > FAR or any(x and y and not x & y for x, y in ((a.who, b.who), (a.firms, b.firms), (a.vers, b.vers))):
        return None
    need = NEED - (SAME_FIRM if a.firms & b.firms else SAME_LAND if a.who & b.who else 0) + PER_DAY * (gap / timedelta(days=1))
    both = weigh(a.bag & b.bag)
    like = both / math.sqrt(max(6, a.own) * max(6, b.own))
    if a.all and b.all:
        more = weigh(a.all & b.all)
        both, like = max(both, more), max(like, more / math.sqrt(a.full * b.full) / LEAD)
    if both < LEAST or like >= need and a.lang == b.lang and renamed(a.title, b.title):
        return None
    return like - need


def bundle(heads):
    """[Head] → ([[同一种语言、同一件事的下标]…], [[不分语言、多半是同一件事的下标]…])。
    从最像的一对并起；两堆之间至少 SHARE 的配对够得上，又没有一对各点了各家公司的，才并成一堆。"""
    links = [(m, a, b) for a, b in itertools.combinations(range(len(heads)), 2) if (m := margin(heads[a], heads[b])) is not None and m >= 0]
    links = [(a, b) for _, a, b in sorted(links, key=lambda x: (-x[0], x[1], x[2]))]
    pile, own = {x: [x] for x in range(len(heads))}, list(range(len(heads)))

    def join(good):
        near = set(good)
        for a, b in good:
            x, y = own[a], own[b]
            if x == y:
                continue
            if any(heads[i].firms and heads[j].firms and not heads[i].firms & heads[j].firms for i in pile[x] for j in pile[y]):
                continue                                    # 各点了各家公司的是两件事，中间那条两家都点了，也不把它们牵成一件
            hits = sum((min(i, j), max(i, j)) in near for i in pile[x] for j in pile[y])
            if hits >= SHARE * len(pile[x]) * len(pile[y]):
                keep, gone = min(x, y), max(x, y)
                pile[keep] += pile.pop(gone)
                for i in pile[keep]:
                    own[i] = keep
        return [sorted(p) for _, p in sorted(pile.items())]
    story = join([(a, b) for a, b in links if heads[a].lang == heads[b].lang])
    return story, join(links)                               # 接着同一种语言的那几堆，再把别的语言并进来


def count(library):
    """精选库的德、英两份文字里，每个记号在几条里出现过。只在一条里出现过的不记（数字要四条以上）。"""
    n, seen = 0, collections.Counter()
    for it in library:
        for lang in ("de", "en"):
            text = " ".join(it.get(f"{k}_{lang}") or "" for k in ("title", "one_liner", "why")).strip()
            if text:
                n += 1
                seen.update(bag(text[:700], lang))
    rows = collections.defaultdict(list)
    for w, c in seen.items():
        if c > (3 if w[0].isdigit() else 1):
            rows[c].append(w)
    return {"n": n, "words": {str(c): " ".join(sorted(rows[c])) for c in sorted(rows)}}


if __name__ == "__main__":
    with open(os.path.join(os.path.dirname(HERE), "data", "精选库.json"), encoding="utf-8") as f:
        table = count(json.load(f)["items"])
    with open(TABLE, "w", encoding="utf-8") as f:
        f.write(json.dumps(table, ensure_ascii=False, indent=0) + "\n")
    print(f"数了 {table['n']} 条，记下 {sum(len(x.split()) for x in table['words'].values())} 个词")
