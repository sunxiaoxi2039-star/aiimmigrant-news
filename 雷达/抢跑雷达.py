#!/usr/bin/env python3
# 抢跑雷达 —— 把一手信源扫一遍，没见过的条目记进台账
# 信源：官方和媒体的 RSS、官方博客首页、中国实验室、GitHub、arXiv、Hugging Face、Hacker News，全部公开免费，不要钥匙
# 可选 --x 加扫 X 官方账号（要借本机的浏览器，云端不跑）
# 产出：抢跑台账.json（去重后的条目）、雷达输出/YYYY-MM-DD.md、今日可抢发.md。只写文件，不发布任何东西
#
# 环境变量：
#   AI_RADAR_DATA  换数据目录
#   AI_RADAR_OUT   换输出目录，缺省放在数据目录里，不弄脏仓根
#   AI_RADAR_CI=1  云端定时任务用：先接上一轮的台账（见 last_round），末尾不刷新本机面板
# 改完跑一遍：python3 雷达/单元测试.py
import collections, itertools, json, os, queue, re, time, hashlib, subprocess, sys, threading, urllib.error, urllib.request, urllib.parse, zlib
import html as _html
from datetime import datetime, timezone, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("AI_RADAR_DATA", os.path.join(BASE, "data"))
OUTDIR = os.environ.get("AI_RADAR_OUT", os.path.join(DATA, "雷达输出"))
LEDGER = os.path.join(DATA, "抢跑台账.json")
TODAY_FISH = os.path.join(OUTDIR, "今日可抢发.md")

UA = {"User-Agent": "Mozilla/5.0 (compatible; FeedReader/1.0)",      # 照实说是订阅阅读器，不装成浏览器
      "Accept-Language": "en,zh;q=0.8"}

HOT_WORDS = re.compile(
    r"llm|language model|gpt|agent|agentic|multimodal|diffusion|transformer|reasoning|"
    r"text.to.video|video generation|image generation|speech|voice|world model|"
    r"embodied|robot|vision|code generation|coding|foundation model|token|context window|"
    r"open.source|benchmark|fine.?tun|quantiz|moe|mixture of experts|glm|qwen|deepseek|"
    r"kimi|minimax|hunyuan|seedance|seedream|omni|video model|3d|spatial", re.I)

# 大鱼：官方发布级关键词（命中且来自官方通道 → 可抢发）
BIG_RE = re.compile(
    r"gpt.?6|astra|o3|o4|claude|gemini|grok|glm|qwen|deepseek|kimi|minimax|hunyuan|"
    r"launch|release|introduc|announc|发布|上新|重磅|亮相|旗舰|benchmark|state.of.the.art|sota", re.I)
OFFICIAL_SRC = ("官方RSS", "官方博客", "中国实验室", "组织Release")

# ---------- 订阅源 ----------
# 一行一路：(名字, 网址, 板块)。名字会写进标题前面的方括号，后面打分、归栏目都按它认，别随手改。
RSS_FEEDS = [
    # —— 模型厂商、平台和专业媒体 ——
    ("OpenAI", "https://openai.com/news/rss.xml", "AI"),
    ("HuggingFace博客", "https://huggingface.co/blog/feed.xml", "AI"),
    ("通义Qwen博客", "https://qwenlm.github.io/blog/index.xml", "AI"),
    ("DeepMind", "https://deepmind.google/blog/rss.xml", "AI"),
    ("Google AI", "https://blog.google/innovation-and-ai/technology/ai/rss/", "AI"),
    ("微软AI", "https://news.microsoft.com/source/topics/ai/feed/", "AI"),
    ("GitHub官方博客", "https://github.blog/ai-and-ml/feed/", "AI"),
    ("NVIDIA生成式AI", "https://developer.nvidia.com/blog/category/generative-ai/feed/", "AI"),
    ("宝玉博客", "https://baoyu.io/feed.xml", "AI"),
    ("Claude Code Release", "https://github.com/anthropics/claude-code/releases.atom", "AI"),
    ("Claude.dev", "https://claude.dev/rss.xml", "AI"),
    ("OpenAI Skills动态", "https://github.com/openai/skills/commits/main.atom", "AI"),
    ("IT之家", "https://www.ithome.com/rss/", "AI"),
    ("TheVerge-AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "AI"),
    # —— 德国和欧洲的科技、金融媒体，德国企业 ——
    ("heise", "https://www.heise.de/rss/heise-atom.xml", "欧洲"),
    ("t3n", "https://t3n.de/rss.xml", "欧洲"),
    ("Golem", "https://www.golem.de/rss.php", "欧洲"),
    ("Tech.eu", "https://tech.eu/feed/", "欧洲"),
    ("TheRegister", "https://www.theregister.com/headlines.atom", "欧洲"),
    ("Sifted", "https://sifted.eu/feed", "欧洲·创投"),
    ("欧洲央行ECB", "https://www.ecb.europa.eu/rss/press.html", "金融"),
    ("SAP新闻室", "https://news.sap.com/feed/", "德企"),
    ("Bosch新闻室", "https://www.bosch-presse.de/pressblog/de/rss.xml", "德企"),
    ("Bitkom协会", "https://www.bitkom.org/rss.xml", "Europa"),
    ("FAZ财经", "https://www.faz.net/rss/aktuell/", "金融"),
    # —— 中文媒体；机器之心、新智元没有可用的订阅源，走 Google News 检索，只取近两天 ——
    ("量子位", "https://www.qbitai.com/feed", "AI中文"),
    ("机器之心(gnews桥)", "https://news.google.com/rss/search?q=%E6%9C%BA%E5%99%A8%E4%B9%8B%E5%BF%83+when:2d&hl=zh-CN&gl=CN&ceid=CN:zh-Hans", "AI中文"),  # 官方 /rss 已死(跳数据服务页)，桥收近2天
    ("新智元(gnews桥)", "https://news.google.com/rss/search?q=%E6%96%B0%E6%99%BA%E5%85%83+when:2d&hl=zh-CN&gl=CN&ceid=CN:zh-Hans", "AI中文"),  # 公众号无官方RSS，桥代收
    ("雷峰网", "https://www.leiphone.com/feed", "AI中文"),
    ("InfoQ中国", "https://www.infoq.cn/feed.xml", "AI中文"),
    ("爱范儿", "https://www.ifanr.com/feed", "AI中文"),
    ("钛媒体", "https://www.tmtpost.com/feed", "AI中文"),
    # —— 英文专业媒体和研究博客 ——
    ("The Decoder", "https://the-decoder.com/feed/", "AI"),
    ("Lex中文精读(乔木)", "https://lex.qiaomu.ai/feed.xml", "AI"),
    ("MarkTechPost", "https://www.marktechpost.com/feed/", "AI"),
    ("TechCrunch-AI", "https://techcrunch.com/category/artificial-intelligence/feed/", "AI"),
    ("ArsTechnica-AI", "https://arstechnica.com/ai/feed/", "AI"),
    ("MIT科技评论AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed", "AI"),
    ("SimonWillison", "https://simonwillison.net/atom/everything/", "AI"),
    ("LatentSpace", "https://www.latent.space/feed", "AI"),  # 含 AINews 日报流
    ("GoogleResearch", "https://research.google/blog/rss/", "AI"),
    ("AWS-ML博客", "https://aws.amazon.com/blogs/machine-learning/feed/", "AI"),
    ("AppleNewsroom", "https://www.apple.com/newsroom/rss-feed.rss", "AI"),
    # —— 研究、评论、创投 ——
    ("AppleML研究", "https://machinelearning.apple.com/rss.xml", "AI"),
    ("GaryMarcus", "https://garymarcus.substack.com/feed", "AI"),          # 评论型，降噪靠打分
    ("TrailofBits", "https://blog.trailofbits.com/feed/", "AI"),           # AI 安全研究一手
    ("404Media", "https://www.404media.co/rss", "AI"),
    ("Newcomer", "https://www.newcomer.co/feed", "AI"),                    # 创投长文
    ("AINews", "https://www.artificialintelligence-news.com/feed/", "AI"),
    # —— 欧洲政策和数字社会 ——
    ("EU数字战略", "https://digital-strategy.ec.europa.eu/en/rss.xml", "AI"),  # 欧盟委员会官方：AI Act / AI Office 一手口径
    ("netzpolitik", "https://netzpolitik.org/feed/", "AI"),                  # 德语数字政策一手，25 条
    ("LeMonde-Pixels", "https://www.lemonde.fr/pixels/rss_full.xml", "AI"),  # 法语科技，全文 feed，20 条
    ("AlgorithmWatch", "https://algorithmwatch.org/en/feed/", "AI"),         # 欧洲算法问责一手研究
    # —— 营销、电商、企业、出海、机器人 ——
    ("OMR", "https://omr.com/de/feed", "Marketing"),                                   # lane=marketing
    ("Horizont", "https://www.horizont.net/news/feed/", "Marketing"),                  # lane=marketing
    ("onlinemarketing.de", "https://onlinemarketing.de/feed", "Marketing"),            # lane=marketing
    ("SearchEngineJournal", "https://www.searchenginejournal.com/feed/", "Marketing"), # lane=marketing
    ("MarketingDive", "https://www.marketingdive.com/feeds/news/", "Marketing"),       # lane=marketing
    ("Digiday", "https://digiday.com/feed/", "Marketing"),                             # lane=marketing
    ("ModernRetail", "https://www.modernretail.co/feed/", "Marketing"),                # lane=marketing
    ("RetailDive", "https://www.retaildive.com/feeds/news/", "Marketing"),             # lane=marketing
    ("Stripe博客", "https://stripe.com/blog/feed.rss", "Marketing"),                   # lane=marketing
    ("GoogleAds&Commerce", "https://blog.google/products/ads-commerce/rss/", "Marketing"),  # lane=marketing
    ("t3n-Marketing", "https://t3n.de/tag/marketing/rss.xml", "Marketing"),         # lane=marketing
    ("SISTRIX", "https://www.sistrix.de/news/feed/", "Marketing"),                  # lane=marketing
    ("Seokratie", "https://www.seokratie.de/feed/", "Marketing"),                   # lane=marketing
    ("FAZ-Wirtschaft", "https://www.faz.net/rss/aktuell/wirtschaft/", "Unternehmen"),  # lane=unternehmen
    ("36氪快讯", "https://www.36kr.com/feed-newsflash", "China"),                       # lane=china
    ("白鲸出海", "https://www.baijing.cn/feed", "China"),                               # lane=china
    ("霞光社", "https://www.xiaguangshe.com/feed", "China"),                            # lane=china
    ("TheRobotReport", "https://www.therobotreport.com/feed/", "Robotik"),             # lane=robotik
    # —— 开发者平台、实验室、从业者博客 ——
    ("GoogleDevelopers", "https://developers.googleblog.com/feeds/posts/default?alt=rss", "AI"),
    ("Databricks", "https://www.databricks.com/feed", "AI"),
    ("MicrosoftResearch", "https://www.microsoft.com/en-us/research/feed/", "AI"),
    ("MIT News AI", "https://news.mit.edu/rss/topic/artificial-intelligence2", "AI"),
    ("SemiAnalysis", "https://semianalysis.com/feed/", "AI"),
    ("Sierra", "https://sierra.ai/rss.xml", "AI"),
    ("TogetherAI", "https://www.together.ai/blog/rss.xml", "AI"),
    ("AI as Normal Technology", "https://www.normaltech.ai/feed", "AI"),
    ("EmbraceTheRed", "https://embracethered.com/blog/index.xml", "AI"),
    ("TomTunguz", "https://tomtunguz.com/index.xml", "AI"),
    ("Cursor Changelog", "https://cursor.com/changelog/rss.xml", "AI"),
    ("BerkeleyRDI", "https://rdi.berkeley.edu/feed.xml", "AI"),
    ("METR", "https://metr.org/feed.xml", "AI"),
    ("HamelHusain", "https://hamel.dev/index.xml", "AI"),
    ("LlamaIndex", "https://medium.com/feed/llamaindex-blog", "AI"),
    ("Midjourney Updates", "https://updates.midjourney.com/rss/", "AI"),
    ("SakanaAI", "https://sakana.ai/feed.xml", "AI"),
    # —— 综合大报、企业新闻室、营销媒体；什么都报的那些只收标题或导语带 AI 字眼的（见 GENERAL_NEWS_SOURCES） ——
    ("Handelsblatt-Schlagzeilen", "https://feeds.cms.handelsblatt.com/schlagzeilen", "欧洲"),
    ("Handelsblatt-Unternehmen", "https://feeds.cms.handelsblatt.com/technologie", "Unternehmen"),      # 名字沿用；公司栏二十条里只有一条讲 AI，12-25 换成科技栏
    ("tagesschau", "https://www.tagesschau.de/index~rss2.xml", "欧洲"),
    ("tagesschau-Wirtschaft", "https://www.tagesschau.de/wirtschaft/index~rss2.xml", "Unternehmen"),
    ("Spiegel-Netzwelt", "https://www.spiegel.de/netzwelt/index.rss", "欧洲"),
    ("Spiegel-Wirtschaft", "https://www.spiegel.de/wirtschaft/index.rss", "Unternehmen"),
    ("ZEIT-Digital", "https://newsfeed.zeit.de/digital/index", "欧洲"),
    ("ZEIT-Wirtschaft", "https://newsfeed.zeit.de/wirtschaft/index", "Unternehmen"),
    ("SZ-Digital", "https://rss.sueddeutsche.de/rss/Digital", "欧洲"),
    ("SZ-Wirtschaft", "https://rss.sueddeutsche.de/rss/Wirtschaft", "Unternehmen"),
    ("WiWo-Technologie", "https://feeds.cms.wiwo.de/rss/technologie", "欧洲"),
    ("WiWo-Unternehmen", "https://feeds.cms.wiwo.de/rss/unternehmen", "Unternehmen"),
    ("NZZ-Technologie", "https://www.nzz.ch/technologie.rss", "欧洲"),
    ("NZZ-Wirtschaft", "https://www.nzz.ch/wirtschaft.rss", "Unternehmen"),
    ("ManagerMagazin-Unternehmen", "https://www.manager-magazin.de/unternehmen/index.rss", "Unternehmen"),
    ("DerStandard-Web", "https://www.derstandard.at/rss/web", "欧洲"),
    ("DerStandard-Wirtschaft", "https://www.derstandard.at/rss/wirtschaft", "Unternehmen"),
    ("ElPais-Tecnologia", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/tecnologia/portada", "欧洲"),
    ("TNW", "https://thenextweb.com/feed", "欧洲"),
    ("FT-Technology", "https://www.ft.com/technology?format=rss", "欧洲"),
    ("Telekom新闻室", "https://www.telekom.com/en/newsroom/latest-updates/media-information.rss.feed.418728.xml", "Unternehmen"),
    ("Henkel新闻室", "https://www.henkel.com/service/en/39580/asFeed/index.xml", "Unternehmen"),
    ("Spotify新闻室", "https://newsroom.spotify.com/feed/", "Unternehmen"),
    ("Salesforce新闻室", "https://www.salesforce.com/news/feed/?bc=OTH", "Unternehmen"),
    ("HubSpot-Marketing", "https://blog.hubspot.com/marketing/rss.xml", "Marketing"),
    ("AdExchanger", "https://www.adexchanger.com/feed/", "Marketing"),
    ("MarTech", "https://martech.org/feed/", "Marketing"),
    # —— Google News 检索桥：Otto、Schwarz 这类公司没有订阅源。检索词里带了 AI 字眼，标题还要再过一道闸（见 GNEWS_TITLE_GATES） ——
    ("欧洲巨头-零售(gnews桥)", "https://news.google.com/rss/search?q=%28%22Otto%20Group%22%20OR%20%22Schwarz%20Gruppe%22%20OR%20Lidl%20OR%20Kaufland%20OR%20Zalando%20OR%20Aldi%20OR%20Rewe%20OR%20Ceconomy%20OR%20%22MediaMarkt%22%29%20%28KI%20OR%20%22k%C3%BCnstliche%20Intelligenz%22%20OR%20AI%20OR%20Agent%29%20when%3A2d&hl=de&gl=DE&ceid=DE:de", "Unternehmen"),
    ("欧洲巨头-工业(gnews桥)", "https://news.google.com/rss/search?q=%28Siemens%20OR%20Bosch%20OR%20BMW%20OR%20%22Mercedes-Benz%22%20OR%20Volkswagen%20OR%20BASF%20OR%20Continental%20OR%20Airbus%29%20%28KI%20OR%20%22k%C3%BCnstliche%20Intelligenz%22%20OR%20%22KI-Agent%22%29%20when%3A2d&hl=de&gl=DE&ceid=DE:de", "Unternehmen"),
    ("欧洲巨头-科技金融(gnews桥)", "https://news.google.com/rss/search?q=%28SAP%20OR%20%22Deutsche%20Telekom%22%20OR%20Allianz%20OR%20%22Deutsche%20Bank%22%20OR%20ASML%20OR%20Ericsson%20OR%20Nokia%20OR%20Spotify%29%20%28KI%20OR%20%22k%C3%BCnstliche%20Intelligenz%22%20OR%20%22KI-Agent%22%29%20when%3A2d&hl=de&gl=DE&ceid=DE:de", "Unternehmen"),
    ("欧洲巨头-泛欧(gnews桥)", "https://news.google.com/rss/search?q=%28Unilever%20OR%20Nestl%C3%A9%20OR%20LVMH%20OR%20%22L%27Or%C3%A9al%22%20OR%20Philips%20OR%20%22Novo%20Nordisk%22%20OR%20Inditex%20OR%20Carrefour%20OR%20Ahold%20OR%20IKEA%20OR%20Adidas%20OR%20Heineken%20OR%20Stellantis%20OR%20Renault%20OR%20Airbus%29%20%28AI%20OR%20%22artificial%20intelligence%22%20OR%20agentic%29%20when%3A2d&hl=en-GB&gl=GB&ceid=GB:en", "Unternehmen"),
    ("欧洲营销智能体(gnews桥)", "https://news.google.com/rss/search?q=%28%22KI-Agent%22%20OR%20%22KI-Agenten%22%20OR%20%22agentic%22%29%20%28Marketing%20OR%20Handel%20OR%20E-Commerce%20OR%20Kundenservice%29%20when%3A1d&hl=de&gl=DE&ceid=DE:de", "Marketing"),
    ("欧洲营销-德语(gnews桥)", "https://news.google.com/rss/search?q=%28KI%20OR%20%22k%C3%BCnstliche%20Intelligenz%22%29%20%28Marketing%20OR%20Werbung%20OR%20E-Commerce%20OR%20Onlinehandel%20OR%20Kundenservice%20OR%20Einzelhandel%29%20when%3A1d&hl=de&gl=DE&ceid=DE:de", "Marketing"),
    ("GEO搜索营销(gnews桥)", "https://news.google.com/rss/search?q=%28%22Generative%20Engine%20Optimization%22%20OR%20GEO%20OR%20%22AI%20Overviews%22%20OR%20%22AI%20Mode%22%20OR%20SEO%29%20%28KI%20OR%20AI%20OR%20ChatGPT%29%20when%3A1d&hl=de&gl=DE&ceid=DE:de", "Marketing"),
]
# 停用的来源：名字留在清单里，不抓。要恢复，先确认订阅源能打开、有新条目，再从这里删掉。
DISABLED_SOURCES = {
    "通义Qwen博客": "最新条目停在 2025-09-22",
    "OpenAI Skills动态": "仓库已弃用，最新提交停在 2026-06-24",
    "Bosch新闻室": "HTTP 403，十次里八次抓不到",
    "SISTRIX": "订阅源是空的",
    "白鲸出海": "停更过两个月；后来出的是出海问答帖，不是新闻",
    "BerkeleyRDI": "只有一条 2021 年的旧文",
    "LlamaIndex": "最新条目停在 2024-03-04",
    "SemiAnalysis": "最新条目停在 2025-09",
    "AINews": "常常连不上，连上了也没有条目",
    "MarTech": "HTTP 403",
}
# 综合大报、企业新闻室、检索桥什么都报：标题或导语里有 AI 字眼才收，别的不进台账。
GENERAL_NEWS_SOURCES = (
    "FAZ财经", "FAZ-Wirtschaft",
    "Handelsblatt-Schlagzeilen", "Handelsblatt-Unternehmen", "tagesschau", "tagesschau-Wirtschaft",
    "Spiegel-Netzwelt", "Spiegel-Wirtschaft", "ZEIT-Digital", "ZEIT-Wirtschaft", "SZ-Digital",
    "SZ-Wirtschaft", "WiWo-Technologie", "WiWo-Unternehmen", "NZZ-Technologie", "NZZ-Wirtschaft",
    "ManagerMagazin-Unternehmen", "DerStandard-Web", "DerStandard-Wirtschaft", "ElPais-Tecnologia", "TNW",
    "FT-Technology", "Telekom新闻室", "Henkel新闻室", "Spotify新闻室", "Salesforce新闻室",
    "欧洲巨头-零售(gnews桥)", "欧洲巨头-工业(gnews桥)", "欧洲巨头-科技金融(gnews桥)", "欧洲巨头-泛欧(gnews桥)",
    "欧洲营销智能体(gnews桥)", "欧洲营销-德语(gnews桥)", "GEO搜索营销(gnews桥)",
)
# 这几家科技媒体更新快、和 AI 无关的占一大半，也过同一道闸。
TECH_NEWS_SOURCES = ("heise", "Golem", "t3n", "36氪快讯")
# 中文宽域源什么都报：标题前 40 个字里有强 AI 词才收。
WIDE_SOURCES = ("IT之家", "量子位", "雷峰网", "InfoQ中国", "爱范儿", "钛媒体",
                "机器之心(gnews桥)", "新智元(gnews桥)", "AppleNewsroom")
_ZH_WORDS = r"人工智能|大模型|GPT|Claude|Gemini|Grok|DeepSeek|Qwen|Kimi|LLM|智能体|OpenAI|Anthropic|英伟达|NVIDIA|算力|Apple Intelligence|Siri"
_WIDE_STRONG = re.compile("AI|" + _ZH_WORDS, re.I)
_ZH_AI = re.compile("(?-i:AI)|" + _ZH_WORDS + "|具身|机器人|智算", re.I)      # 要拿来看导语，AI 只认大写：Taiwan、email 里也有 ai
_CJK = re.compile("[\u4e00-\u9fff]")

# 德、英、西、法文标题里的 AI 字眼。标题常常只写产品名、公司名，不写 AI，所以这些名字要常补。
# 前一行分大小写：人名 Ki、Ai 不算，德语动词 bot 也不算。
GENERAL_AI_WORDS = re.compile(
    r"\b(?:AI|KI|IA)\b|\bKIs\b|\b(?:LLM|GPT|GPU|Bot)s?\b|\bxAI\b|\bn8n\b"
    r"|(?i:K[üu]nstliche[rn]?\s+Intelligenz|artificial intelligence|inteligencia artificial|intelligence artificielle"
    r"|machine learning|maschinelle[sn] Lernen|Deep Learning|Sprachmodell|ChatGPT|OpenAI|Anthropic|\bClaude\b|\bGemini\b"
    r"|Copilot|Nvidia|Mistral|DeepSeek|DeepMind|Agentforce|Aleph Alpha|Black Forest|Chatbot|Roboter|Robot"
    r"|\bGenAI\b|\bGrok\b|\bQwen\b|\bLlama ?\d|\bSiri\b|Apple Intelligence|Perplexity|\bDeepL\b|Midjourney|\bSora\b|\bSuno\b"
    r"|Coreweave|Parloa|\bHelsing\b|ElevenLabs|Synthesia|Deepfake|Superintelligen|Vibe[- ]Cod"
    r"|Rechenzentr|Datenzentr|data ?cent(?:er|re)|centros? de datos|Supercomputer|Halbleiter|\bChips?\b|Chipmaker"
    r"|autonomous agents?|agentic)")
# 带着上面的词、说的却是别的事：割草机、吸尘器、同名的人。判之前先抹掉。
NOT_AI = re.compile(r"(?:Mäh|Saug|Wisch|Putz)-?roboter|Jean-Claude|Claude (?:Monet|Debussy|Chabrol)|Kartoffelchips", re.I)
# 导语比标题长，带歧义的词多，只认这几个明说的。
_LEAD_AI = re.compile(r"\b(?:AI|KI|IA)\b|\b(?:LLM|GPT)s?\b|(?i:K[üu]nstliche[rn]?\s+Intelligenz|artificial intelligence"
                      r"|inteligencia artificial|intelligence artificielle|ChatGPT|OpenAI|Anthropic|Sprachmodell|Chatbot)")

# Google News 按正文命中，标题常常和检索的公司、话题没关系，所以检索桥还要再过一道：
#    公司桥：整条标题里要点到所查公司之一（末尾的媒体名也算，那是公司自家新闻室发的）；
#    营销桥：去掉末尾的媒体名以后，要有营销、电商、零售、客服这类词，不然「Telecom Handel」这种媒体名就混过去了；
#    「某某 Aktie: …」这种股评模板、下面点名的几家媒体，哪座桥都不收。
_CO = lambda names: re.compile(r"\b(?:" + names + r")s?\b", re.I)
GNEWS_TITLE_GATES = {  # 桥名: (标题闸, 是否先去掉尾部媒体名)
    "欧洲巨头-零售(gnews桥)": (_CO(r"Otto|Schwarz[- ]Gruppe|Schwarz Digits|STACKIT|Lidl|Kaufland|Zalando|Aldi|Rewe|Ceconomy|Media ?Markt(?:Saturn)?"), False),
    "欧洲巨头-工业(gnews桥)": (_CO(r"Siemens|Bosch|BMW|Mercedes(?:-Benz)?|Volkswagen|VW|BASF|Conti(?:nental)?|Airbus"), False),
    "欧洲巨头-科技金融(gnews桥)": (_CO(r"SAP|Telekom|T-Systems|Allianz|Deutsche[- ]Bank|ASML|Ericsson|Nokia|Spotify"), False),
    "欧洲巨头-泛欧(gnews桥)": (_CO(r"Unilever|Nestl[eé]|LVMH|L['’]?Or[eé]al|Philips|Novo Nordisk|Inditex|Zara|Carrefour|Ahold|Delhaize|IKEA|Adidas|Heineken|Stellantis|Renault|Airbus"), False),
    "欧洲营销智能体(gnews桥)": (re.compile(
        r"Marketing|(?<!be)(?<!ge)(?<!an)(?<!ab)(?<!\ber)Werb(?:ung|e)|Advertis|\bAds?\b(?![- ]hoc)|Kampagne|\bMarken?\b|\bBrand(?:s|ing)?\b|\bSEO\b|(?-i:\bGEO\b)"
        r"|Kundenservice|Kundendienst|Kundensupport|Kundenerlebnis|Customer|Vertrieb|\bSales\b|\bCRM\b"
        r"|E-?Commerce|Onlineshop|Online-Shop|\bShops?\b|Retail|Einzelhandel|Onlinehandel|Online-Handel|händler"
        r"|\bHandel\b|Commerce\b|Shopping|Einkauf|Anzeigen|Influencer|Social Media|Call ?-?Center|TV-Spot|Agenturen\b|Agenturnetz"
        r"|\bOtto\b|Zalando", re.I), True),
}
# 上面 Werbung / Werbe 前面挡掉 be、ge、an、ab 和词首的 er，不然「Wettbewerber」「Bewerbung」「Abwerbung」「erwerben」也算营销词；「KI-Werbung」照收。
_MKT_PAT = GNEWS_TITLE_GATES["欧洲营销智能体(gnews桥)"][0]
GNEWS_TITLE_GATES["欧洲营销-德语(gnews桥)"] = (_MKT_PAT, True)
GNEWS_TITLE_GATES["GEO搜索营销(gnews桥)"] = (re.compile(_MKT_PAT.pattern + r"|Generative Engine|AI[- ]Overviews?|AI[- ]Mode|KI-Antwort|KI-Suche|AI[- ]Search"
    r"|KI-Modus|KI-Übersicht|Übersicht mit KI|Crawler|Klicks|Suchmaschine|Suchergebnis|Google-Suche|Sichtbarkeit|Ranking|zitiert|erwähnt|\bVerlagen?\b", re.I), True)
# 营销桥的噪声：培训班、讲座、课程页、招聘启事，还有「用 AI 去掉电视广告」这类小技巧，标题（含媒体名）撞上就不收。
_MKT_NOISE = re.compile(r"Werkstatt|Workshop|Seminar|Webinar|Schulung|Lehrgang|Weiterbildung|Masterclass"
    r"|(?:Online|KI|Video)-?[Kk]urs\b|\bdasauge\b|\((?:[mwdfx]/){2}[mwdfx]\)"
    r"|(?:Smart-?TV|Fernseher|Android-TV|Fire ?TV).{0,60}Werb|Werb.{0,60}(?:Smart-?TV|Fernseher|Android-TV|Fire ?TV)", re.I)
GNEWS_NOISE = {n: _MKT_NOISE for n in ("欧洲营销智能体(gnews桥)", "欧洲营销-德语(gnews桥)", "GEO搜索营销(gnews桥)")}
GNEWS_TICKER = re.compile(r"Aktie\s*:", re.I)
_AGENTS = re.compile(r"\bAgenten?\b", re.I)          # 检索桥查的就是 AI 智能体，单写 Agent 也算；大报里这个词多半是间谍、经纪人
# 末尾的媒体名：最后一个「空格 + 横线 + 空格」后面那段。媒体名自己可以带连字符（e-commerce magazin、ad-hoc-news.de）。
_GNEWS_PUBLISHER_TAIL = re.compile(r"\s+[-–—|]\s+((?:(?!\s[-–—|]\s).){1,80})$")
# 末尾是这些媒体的不收：机器翻译站和搬运站、付费发稿站、荐股站。
GNEWS_SKIP_PUBLISHERS = re.compile(
    r"Vietnam\.vn|Unite\.AI|(?:\w+\.)?36kr(?:\.com)?|shattered\.io|tech-insider\.org|joinmares\.com|Unisba Media"
    r"|openPR(?:\.de)?|businessportal24|(?:www\.)?markt-kom\.com"
    r"|Der Aktionär|finanzen\.net|Finanzen100|Finanztrends|Börse (?:Express|Global|Online)|wallstreet:? ?online|TipRanks|Simply Wall St", re.I)


def gnews_title_ok(name, title):
    """检索桥的标题闸。不在 GNEWS_TITLE_GATES 里的来源一律放行。"""
    gate = GNEWS_TITLE_GATES.get(name)
    if gate is None:
        return True
    pat, strip_tail = gate
    tail = _GNEWS_PUBLISHER_TAIL.search(title)
    if tail and GNEWS_SKIP_PUBLISHERS.fullmatch(tail.group(1).strip()):
        return False
    core = title[:tail.start()] if tail and strip_tail else title
    if GNEWS_TICKER.search(core):
        return False
    noise = GNEWS_NOISE.get(name)
    if noise is not None and noise.search(title):
        return False
    return bool(pat.search(core))


_INVISIBLE = re.compile("[\u00ad\u200b\u200c\u200d\ufeff]")      # 软连字符、零宽空格：夹在词中间，会让关键词对不上


def plain(title):
    """判之前先收拾标题：还原 &amp; 这类 HTML 实体，去掉看不见的字符。"""
    return _INVISIBLE.sub("", _html.unescape(title or ""))[:300]


def about_ai(title, lead=""):
    """说的是不是 AI：看标题，标题里没有再看导语。中文另用一张词表。"""
    if _CJK.search(title):
        return bool(_ZH_AI.search(title) or _ZH_AI.search(lead))
    return bool(GENERAL_AI_WORDS.search(NOT_AI.sub(" ", title)) or _LEAD_AI.search(lead))


def rss_title_ok(name, title, lead=""):
    """订阅源的标题闸，每条标题都过。宽域源看标题前 40 个字；大报、科技媒体看标题和导语；检索桥去掉末尾的媒体名
    （CHIP、Unite.AI 这种名字里就带着 AI 字眼）再看标题，然后过桥闸；其余放行。"""
    t = plain(title)
    if name in WIDE_SOURCES:
        return bool(_WIDE_STRONG.search(t[:40]))
    if name in GNEWS_TITLE_GATES:
        core = _GNEWS_PUBLISHER_TAIL.sub("", t)
        return (about_ai(core) or bool(_AGENTS.search(core))) and gnews_title_ok(name, t)
    if name in GENERAL_NEWS_SOURCES or name in TECH_NEWS_SOURCES:
        return about_ai(t, lead)
    return True


HTML_CHANNELS = [  # (名字, URL, 卡片链接正则)
    ("Anthropic", "https://www.anthropic.com/news", r'href="(/news/[a-z0-9-]+)"'),
    ("DeepMind", "https://deepmind.google/blog/", r'href="(https://blog\.google/(?:[a-z0-9-]+/){2,6})"'),  # 文章都在 blog.google 上
    ("Meta AI", "https://ai.meta.com/blog/", r'href="((?:https://ai\.meta\.com)?/blog/[^"?]+)"'),  # 链接有时带域名，有时不带
    ("Mistral", "https://mistral.ai/news", r'href="(/news/[a-z0-9-]+)"'),
    ("Cohere", "https://cohere.com/blog", r'href="(/blog/[a-z0-9-]+)"'),
    ("WorldLabs", "https://www.worldlabs.ai/blog", r'href="(/blog/[a-z0-9-]+)"'),
    ("DeepSeek", "https://api-docs.deepseek.com/news/", r'href="(/news/[a-z0-9_-]+)"'),
    # —— 没有订阅源的官方博客，看首页上的链接 ——
    ("Fireworks", "https://fireworks.ai/blog", r'href="(/blog/[a-z0-9-]+)"'),
    ("Suno", "https://suno.com/blog", r'href="(/blog/[a-z0-9-]+)"'),
    # xAI 常回 403，抓不到就跳过
    ("xAI News", "https://x.ai/news", r'href="(/news/[a-z0-9-]+)"'),
]
CN_HF_AUTHORS = ["deepseek-ai", "Qwen", "zai-org", "moonshotai", "MiniMaxAI",
                 "Tencent-Hunyuan", "ByteDance-Seed"]
GH_ORGS = ["zai-org", "Tencent-Hunyuan", "deepseek-ai", "moonshotai", "MiniMaxAI"]

X_CORE = ["OpenAI", "AnthropicAI", "GoogleDeepMind", "xai", "MistralAI", "deepseek_ai",
          "AlibabaQwen", "MiniMaxAI", "rohanpaul_ai", "testingcatalog", "ArtificialAnlys",
          "ClementDelangue", "emollick", "SemiAnalysis_", "OpenBMB", "alibaba_cloud"]
# 轮播账号：上面的核心账号每轮都查，这些每轮换一批。
# 为什么轮播而不是一股脑塞进一条查询：from_x_official 只取搜索页前 12 条 article，
# 账号越多，一线实验室的首发越容易被个人号挤出窗口——核心恒在、其余每轮换一批，覆盖不牺牲抢跑。
X_ROTATION = ["alexandr_wang", "kimmonismus", "omarsar0", "mark_k", "dexhorthy", "haider1",
              "karminski3", "AISafetyMemes", "EMostaque", "natolambert", "AYi_AInotes",
              "dongxi_nlp", "dair_ai", "frxiaobei", "completeskeptic", "elonmusk",
              "ericzakariasson", "fchollet", "gdb", "poteto", "finkd", "OpenRouter",
              "XiaomiMiMo", "arena", "cohere", "EpochAIResearch", "MeshyAI",
              "PeterMcCrory", "steipete", "PixVerse", "ZHO_ZHO_ZHO", "cb_doge",
              "AIatMeta", "sama", "AravSrinivas", "OfficialLoganK", "Thom_Wolf",
              "Baidu_Inc", "HuaweiCloud1", "Kling_ai", "Replit", "runwayml"]
X_ROTATE_N = 8          # 每轮带几个轮播账号


def x_query(hour=None):
    """核心账号恒在 + 轮播账号按 UTC 小时切片 → x.com 搜索用的 URL 编码查询串。
    42 个轮播账号 ÷ 每轮 8 个 ≈ 6 轮跑完一圈（雷达每小时一轮，半天覆盖全清单）。"""
    if hour is None:
        hour = datetime.now(timezone.utc).hour
    picked = list(X_CORE)
    if X_ROTATION:
        start = (hour * X_ROTATE_N) % len(X_ROTATION)
        picked += [X_ROTATION[(start + k) % len(X_ROTATION)]
                   for k in range(min(X_ROTATE_N, len(X_ROTATION)))]
    return "%20OR%20".join("from%3A" + h for h in picked)


def decode_feed(raw, ctype=""):
    """字节 → 文字。先按 UTF-8；解不动才按它自己声明的编码。有的订阅源是 ISO-8859-1，硬按 UTF-8 解会把 ä ö ü ß 全丢掉。
    声明 latin-1 的按 cp1252 解，和浏览器一致。"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    m = re.search(rb'<\?xml[^>]*encoding=["\']([\w.-]+)', raw[:200]) or \
        re.search(rb'charset=["\']?([\w.-]+)', (ctype or "").encode("ascii", "ignore"), re.I)
    name = m.group(1).decode("ascii").lower() if m else "utf-8"
    try:
        return clean(raw.decode("cp1252" if name in ("iso-8859-1", "latin-1", "latin1") else name, "ignore"))
    except LookupError:
        return raw.decode("utf-8", "ignore")


def clean(text):
    """半个表情（孤立的代理字符）写不进文件，换成问号。"""
    return text.encode("utf-8", "replace").decode("utf-8")


# ---------- 抓网页 ----------
# 来源有一百多路。一路一路抓，碰上几家同时没反应，就会把云端任务拖过时限。所以：
#   不同网站一起抓；同一家网站排队抓，两次之间歇一下；
#   每个网址、每一路都有时限，到点就带着手上的结果往下走，没抓到的记一行日志，下一轮再来。
# 最坏的情况：订阅源 8 分钟 + 博客首页 2 分钟 + 另外 7 路各 1 分钟，再加接上一轮的两次 git 各 1 分半 = 20 分钟。
WORKERS = 8                  # 最多同时抓几家网站
SITE_GAP = 1                 # 同一家网站，两次请求之间隔几秒
TRIES = 2                    # 连不上、超时、对方出错（5xx）时一共试几次
RETRY_GAP = 2                # 再试之前歇几秒
FEEDS_LIMIT = 480            # 全部订阅源一共最多几秒
PAGES_LIMIT = 120            # 全部博客首页一共最多几秒
ROUTE_LIMIT = 60             # 别的路，每一路最多几秒
MAX_BYTES = 10 * 2 ** 20     # 一个网址最多收多少字节

Page = collections.namedtuple("Page", "status text etag modified")
_route_end = None            # 现在这一路最晚抓到什么时候，main 每开始一路就重设
_told_off = {}               # 这一轮叫我们别再来的网站：{网站: 状态码}


def site_of(url):
    """网址属于哪家网站：域名的最后两段。news.google.com 和 google.com 算同一家。"""
    return ".".join((urllib.parse.urlsplit(url).hostname or "").split(".")[-2:])


HOSTNAME = re.compile(r"(?:[a-z0-9_](?:[a-z0-9_-]*[a-z0-9])?\.)+[a-z](?:[a-z0-9-]*[a-z0-9])")
_INSIDE = re.compile(r"\.(?:localhost|local|localdomain|internal|intranet|lan|home|corp|private|test|invalid|example|arpa|onion)$")


def may_follow(url, own=None):
    """对方让我们转去这个网址，跟不跟。只看地址，不发请求。
    跟的：http(s)、平常那两个端口、公网上的域名；own 给了，还得在这几个域名底下。直接写 IP 的、本机和内网的名字、带用户名的，都不跟。"""
    try:
        p = urllib.parse.urlsplit(url)
        host, port = (p.hostname or "").rstrip("."), p.port
    except ValueError:
        return False
    if p.scheme not in ("http", "https") or p.username is not None or p.password is not None or port not in (None, 80, 443):
        return False
    if not HOSTNAME.fullmatch(host) or _INSIDE.search(host):
        return False
    return own is None or any(host == h or host.endswith("." + h) for h in own)


class _Follow(urllib.request.HTTPRedirectHandler):
    """跟过去之前先看地址。不该跟的，当对方回了个错，这一路这一轮算没抓到。"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        own = getattr(req, "own", None)
        if not may_follow(newurl, own):
            raise urllib.error.HTTPError(req.full_url, code, "要转到别处去，没跟", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.own = own
        return new


_opener = urllib.request.build_opener(_Follow)


def unzip(raw):
    """对方压缩过的内容 → 原文。拆开以后太大的不收，拆到一半就没了的算没收完。"""
    d = zlib.decompressobj(31)
    try:
        out = d.decompress(raw, MAX_BYTES + 1)
    except zlib.error as e:
        raise ValueError(f"压缩包拆不开：{e}")
    if len(out) > MAX_BYTES:
        raise ValueError(f"超过 {MAX_BYTES // 2 ** 20} MB，不收")
    if not d.eof:
        raise ConnectionError("没收完就断了")
    return out


def _get(url, headers, timeout, end, own=None):
    """请求一次。边收边看时间和大小：有的服务器隔几秒才吐几个字节，光靠连接超时拦不住。"""
    until = min(end, time.monotonic() + timeout)
    req = urllib.request.Request(url, headers={**UA, **headers})
    req.own = own
    with _opener.open(req, timeout=max(0.1, until - time.monotonic())) as r:
        raw, want = bytearray(), r.length          # want：对方报的长度，没报就是 None
        while len(raw) != want:
            part = r.read1(65536)
            if not part:
                break
            raw += part
            if len(raw) > MAX_BYTES:
                raise ValueError(f"超过 {MAX_BYTES // 2 ** 20} MB，不收")
            if len(raw) != want and time.monotonic() > until:
                raise TimeoutError(f"{timeout} 秒没收完")
        if want and len(raw) < want:
            raise ConnectionError("没收完就断了")
        if (r.headers.get("Content-Encoding") or "").lower() in ("gzip", "x-gzip"):
            raw = unzip(raw)
        return Page(r.status, decode_feed(bytes(raw), r.headers.get("Content-Type")), r.headers.get("ETag"), r.headers.get("Last-Modified"))


def _get_patiently(url, headers, timeout, end, own=None):
    """抓一个网址，出错就歇一下再试。403、404 不再试：再敲一次也不会给，只会招人烦。
    对方说来得太勤（429），或者让过一阵再来（503 带 Retry-After），这一轮就不再找这家网站，它剩下的网址也不抓了。"""
    site = site_of(url)
    if site in _told_off:
        raise ConnectionError(f"{site} 刚回了 {_told_off[site]}，这一轮不再找它")
    for n in range(TRIES):
        try:
            return _get(url, headers, timeout, end, own)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 304:                      # 带着 ETag 问的，对方说没变
                return Page(304, "", None, None)
            err = e
            if e.code == 429 or e.code == 503 and e.headers.get("Retry-After"):
                _told_off[site] = e.code
            if e.code < 500 or site in _told_off:
                break
        except Exception as e:
            err = e
        if n + 1 < TRIES:
            if time.monotonic() + RETRY_GAP > end:
                break
            time.sleep(RETRY_GAP)
    raise err


def fetch_all(urls, limit, timeout=25, headers=None, own=None):
    """一起抓一批网址，返回同样长、同样顺序的结果：抓到的是 Page，没抓到的是异常。headers：{网址: 额外的请求头}。
    own：{网址: 它自己的几个域名}，给了的，对方让转到别家去就不跟。
    最多等 limit 秒。还卡着的那几个不等了，它们在后台线程里，程序结束时一起停。"""
    end = time.monotonic() + limit
    out = [TimeoutError("时间用完，没抓到")] * len(urls)
    if limit <= 0:
        return out
    sites, line = {}, queue.SimpleQueue()
    for i, url in enumerate(urls):
        sites.setdefault(site_of(url), []).append(i)
    for group in sorted(sites.values(), key=len, reverse=True):      # 网址最多的那家先开工，免得最后只剩它在排队
        line.put(group)

    def work():
        while True:
            try:
                group = line.get_nowait()
            except queue.Empty:
                return
            for n, i in enumerate(group):
                if n:
                    time.sleep(SITE_GAP)
                if time.monotonic() >= end:
                    return
                try:
                    out[i] = _get_patiently(urls[i], (headers or {}).get(urls[i], {}), timeout, end, (own or {}).get(urls[i]))
                except Exception as e:
                    out[i] = e

    crew = [threading.Thread(target=work, daemon=True) for _ in range(min(WORKERS, len(sites)))]
    for t in crew:
        t.start()
    for t in crew:
        t.join(max(0.0, end - time.monotonic()))
    return list(out)                               # 抄一份：过了时限才回来的结果不再算数


def http(url, timeout=25):
    """抓一个网址，返回文字；抓不到就抛异常。同一路里的几个网址共用 ROUTE_LIMIT 秒，用完就不再发请求。"""
    left = ROUTE_LIMIT if _route_end is None else _route_end - time.monotonic()
    page = fetch_all([url], left, timeout)[0]
    if isinstance(page, Exception):
        raise page
    return page.text


def load_ledger():
    if os.path.exists(LEDGER):
        d = json.load(open(LEDGER, encoding="utf-8"))
    else:
        d = {}
    d.setdefault("seen", {})
    d.setdefault("items", {})                      # 全字段的条目，后面打分、写卡都从这里读
    return d


def _git(*args):
    return subprocess.run(["git", "-C", os.path.dirname(BASE), *args], capture_output=True, text=True, encoding="utf-8",
                          check=True, timeout=90, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).stdout


def last_round():
    """上一轮的（台账，摘要缓存）。云端每一轮都从 main 起头，上一轮抓到的只在它自己那条影子分支里，不接过来就丢了：
    一天跑三轮，只有最后一轮的用得上。还没有上一轮、取不下来、读不出来，都返回空的，照常从 main 起头。"""
    try:
        names = re.findall(r"refs/heads/(ci/shadow-\d{8}-\d{6})$", _git("ls-remote", "--heads", "origin", "ci/shadow-*"), re.M)
        if not names:
            print("没有上一轮可接，从 main 的台账起头")
            return {}, {}
        name = max(names)
        _git("fetch", "-q", "--no-tags", "origin", "refs/heads/" + name)
        if "BEIJING_AS_GMT" not in _git("show", "FETCH_HEAD:雷达/抢跑雷达.py"):
            print(f"{name} 是修好时间和编码之前抓的，不接，从 main 的台账起头")
            return {}, {}
        book, texts = (json.loads(_git("show", "FETCH_HEAD:" + f)) for f in ("data/雷达/抢跑台账.json", "data/引擎产物/摘要缓存.json"))
        if not all(isinstance(d, dict) for d in (book, book.get("seen"), book.get("items"), texts)):
            raise ValueError("格式不对")
        print(f"接上一轮 {name}：它的台账 {len(book['items'])} 条")
        return book, texts
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError) as e:
        print("上一轮接不上，从 main 的台账起头:", (getattr(e, "stderr", "") or repr(e)).strip()[:200])
        return {}, {}


def mark(ledger, url_or_sig, meta="", src=""):
    """记录新信号到台账：seen 记 URL→when stamp；items 存全字段。
    兼容两种调用：(url, meta, src) 与 (sig_dict)。"""
    if isinstance(url_or_sig, dict):
        sig = url_or_sig
        url = (sig.get("url") or "").strip()
        meta = sig.get("title", "") or meta
        src = sig.get("src", "") or src
        pub = sig.get("pub")
        note = (sig.get("note") or "")[:200]
        sector = sig.get("sector", "")
        fresh = bool(sig.get("fresh", False))
    else:
        url = url_or_sig
        pub = None
        note = ""
        sector = ""
        fresh = False
    if not url:
        return False
    h = hashlib.md5(url.encode()).hexdigest()
    if h in ledger.get("seen", {}):
        return False
    ledger.setdefault("seen", {})[h] = {
        "url": url, "when": datetime.now().isoformat(timespec="seconds"),
        "meta": meta, "src": src}
    ledger.setdefault("items", {})[h] = {
        "url": url, "title": meta, "src": src, "sector": sector,
        "pub": pub, "note": note, "fresh": fresh,
        "when": datetime.now().isoformat(timespec="seconds")}
    return True


def ledger_key(url):
    return hashlib.md5(url.strip().encode()).hexdigest()


def is_gnews(url):
    """检索桥给的跳转链接，不是原文网址。"""
    return "://news.google.com/" in (url or "")


def story_key(title, url):
    """同一篇稿子的认法：去掉前面的「[来源名]」，跳转链接再去掉末尾的媒体名，只看字母和数字。
    不到 12 个字节的（一个汉字算 3 个）不认，返回空的，免得撞题。"""
    t = re.sub(r"^(?:\[[^\]]{1,60}\]\s*)+", "", _html.unescape(title or "")).strip()
    key = re.sub(r"[\W_]+", "", _GNEWS_PUBLISHER_TAIL.sub("", t) if is_gnews(url) else t).casefold()
    return key if len(key.encode()) >= 12 else ""


LEDGER_MAX = 8000            # 台账最多记几条
HANDOVER = "交给摘要抓取器.json"


def page_keys():
    """页面上还在用的条目（精选库和往期）在台账里的键。有一份读不出来就返回 None：这一轮不删，免得删错。"""
    root, urls = os.path.dirname(BASE), []
    try:
        with open(os.path.join(root, "data", "精选库.json"), encoding="utf-8") as f:
            for it in json.load(f)["items"]:
                urls += [it["url"]] + [c["url"] for c in it.get("clusters") or [] if c.get("url")]
        with open(os.path.join(root, "api", "v1", "archive.json"), encoding="utf-8") as f:
            urls += [it["url"] for day in json.load(f)["days"] for it in day["items"]]
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("  页面数据读不出来，这一轮台账不删旧的:", repr(e)[:120])
        return None
    return {ledger_key(u) for u in urls}


def trim(book, keep):
    """台账封顶：多出来的从最早记进来的删起，keep 里的不删。留下的顺序不变。"""
    over = max(0, len(book) - LEDGER_MAX)
    old = set(sorted((k for k in book if k not in keep), key=lambda k: str(book[k].get("when")))[:over])
    return {k: v for k, v in book.items() if k not in old}


def save_json(path, obj):
    """先写临时文件再换名，中途被停掉也不会留下半截文件。"""
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def since(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")


def since_compact(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y%m%d")


# ---------- 各路信源 ----------
def from_arxiv():
    url = ("http://export.arxiv.org/api/query?search_query="
           + urllib.parse.quote(
               "(cat:cs.AI OR cat:cs.CL OR cat:cs.CV OR cat:cs.LG OR cat:cs.RO)"
               f" AND submittedDate:[{since_compact(3)}0000 TO {since_compact(0)}2359]")
           + "&sortBy=submittedDate&sortOrder=descending&max_results=60")
    try:
        xml = http(url, 30)
    except Exception as e:
        print("  arXiv 失手:", e); return []
    out = []
    for m in re.finditer(r"<entry[^>]*>(.*?)</entry>", xml, re.S):
        e = m.group(1)
        t = re.search(r"<title>(.*?)</title>", e, re.S)
        link = re.search(r"<id>(.*?)</id>", e)
        summ = re.search(r"<summary>(.*?)</summary>", e, re.S)
        if not (t and link): continue
        title = re.sub(r"\s+", " ", t.group(1)).strip()
        s = re.sub(r"\s+", " ", summ.group(1)).strip() if summ else ""
        if HOT_WORDS.search(title + " " + s[:400]):
            out.append({"src": "arXiv论文", "title": title, "url": link.group(1).strip(),
                        "score": 3, "note": s[:160]})
    return out


def from_github():
    url = ("https://api.github.com/search/repositories?q=" + urllib.parse.quote(
        f"created:>{since(3)} " + "(llm OR agent OR diffusion OR multimodal OR rag OR vision)")
        + "&sort=stars&order=desc&per_page=25")
    try:
        j = json.loads(http(url))
    except Exception as e:
        print("  GitHub 失手:", e); return []
    out = []
    for it in j.get("items", []):
        if HOT_WORDS.search((it.get("description") or "") + " " + it.get("name", "")):
            out.append({"src": "GitHub代码", "title": it["full_name"], "url": it["html_url"],
                        "score": 3 + min(2, it.get("stargazers_count", 0) // 100),
                        "note": f"★{it.get('stargazers_count',0)} {(it.get('description') or '')[:120]}"})
    return out


def _hf_models(q):
    return json.loads(http("https://huggingface.co/api/models?" + q, 30))


def from_hf_papers():
    """HuggingFace 每日精选论文。
    走 HF 官方 daily_papers API：每天 30+ 篇社区点赞高的 arXiv 论文。
    不走 RSS（huggingface.co/papers 无 RSS 端点）。"""
    try:
        # 拉过去 2 天的 daily papers（防单日漏抓）
        all_papers = []
        for d in range(2):
            day = (datetime.now(timezone.utc) - timedelta(days=d)).strftime("%Y-%m-%d")
            url = f"https://huggingface.co/api/daily_papers?date={day}"
            try:
                j = json.loads(http(url, 30))
            except Exception:
                continue
            if not isinstance(j, list):
                continue
            all_papers.extend(j)
    except Exception as e:
        print("  HF Papers 失手:", e); return []
    out = []
    seen_ids = set()
    for wrap in all_papers:
        # HF API 返回 [{paper: {id, title, upvotes, ...}, ...}]，每条包在 paper 键里
        it = wrap.get("paper") if isinstance(wrap, dict) else None
        if not isinstance(it, dict):
            continue
        pid = it.get("id", "").strip() if isinstance(it.get("id"), str) else str(it.get("id", ""))
        if not pid or pid in seen_ids:
            continue
        seen_ids.add(pid)
        title = (it.get("title") or "").strip()
        if not title:
            continue
        upvotes = it.get("upvotes") or 0
        # 阈值：5 赞以上（HF 论文社区门槛低，热度按赞数排）
        if upvotes < 5:
            continue
        # arXiv 论文页（huggingface.co/papers/{id} 也行）
        url = f"https://huggingface.co/papers/{pid}"
        pub = it.get("publishedAt")  # aware ISO
        # 作者
        authors = [a.get("name", "?") for a in (it.get("authors") or [])[:3]]
        auth_str = " · ".join(authors)
        note_parts = [f"赞{upvotes}"]
        if auth_str:
            note_parts.append(auth_str)
        note = " | ".join(note_parts)
        # 摘要做 note 备份（≤200）
        summary = (it.get("summary") or "").strip()
        if summary:
            note = f"{note} | {summary[:160]}"
        out.append({"src": "HFPapers", "title": title, "url": url,
                    "score": 3 + min(3, upvotes // 10), "note": note[:200],
                    "pub": pub, "sector": "研究"})
    print(f"  HF Papers: {len(out)} 条（API daily_papers，过去 2 天）")
    return out


def from_hf_global():
    try:
        j = _hf_models("sort=createdAt&direction=-1&limit=40")
    except Exception as e:
        print("  HF全球 失手:", e); return []
    out = []
    for it in j:
        name = it.get("modelId") or it.get("id") or ""
        dl = it.get("downloads", 0) or 0
        likes = it.get("likes", 0) or 0
        if dl < 200 and likes < 5:
            continue
        if HOT_WORDS.search(name + " " + " ".join(it.get("tags", [])[:8])):
            out.append({"src": "HuggingFace模型", "title": name,
                        "url": f"https://huggingface.co/{name}",
                        "score": 2, "note": f"下载{dl} 赞{likes}"})
    return out


def from_cn_labs():
    """中国实验室 HF 专项：每家最新模型，全收（他们发什么都算信号）"""
    out = []
    for author in CN_HF_AUTHORS:
        try:
            j = _hf_models(f"author={author}&sort=createdAt&direction=-1&limit=3")
        except Exception as e:
            print(f"  {author} 失手:", e); continue
        for it in j:
            name = it.get("modelId") or it.get("id") or ""
            if not name: continue
            out.append({"src": "中国实验室", "title": name,
                        "url": f"https://huggingface.co/{name}",
                        "score": 4, "note": f"{author} 新模型 下载{it.get('downloads',0)}"})
        time.sleep(0.5)
    return out


def from_hn():
    try:
        j = json.loads(http("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=30"))
    except Exception as e:
        print("  HN 失手:", e); return []
    out = []
    for h in j.get("hits", []):
        title = h.get("title") or ""
        u = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
        if HOT_WORDS.search(title):
            out.append({"src": "HN热议", "title": title, "url": u,
                        "score": 1 + min(3, (h.get("points") or 0) // 100),
                        "note": f"{h.get('points',0)}分/{h.get('num_comments',0)}评"})
    return out


ENTRIES = 15                 # 每路看前几条
ENTRIES_MAX = 100            # 再往后看到第几条。两次抓取隔七八个小时，更新快的一家早就刷过去几十条了；后面这些只收两天内、和 AI 有关的
FIRST_ONLY = ("机器之心(gnews桥)", "新智元(gnews桥)")      # 这两座桥搜的是媒体名，后面多半是搬运，只看前 15 条
LEAD = 300                   # 导语看前几个字符


def parse_feed(name, xml):
    """订阅源 → [(标题, 网址, 发布时间, 导语)]，RSS 和 Atom 都认，最多 ENTRIES_MAX 条。导语只在判收不收时用一下，不进台账。
    空白、普通网页、断掉的 XML 里认不出条目，返回空表。"""
    text = lambda e, tag: re.search(rf"<{tag}\b[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{tag}>", e, re.S)

    def entry(e, link, pub):
        t, lead = text(e, "title"), text(e, "description") or text(e, "summary")
        return (t.group(1) if t else "", link.group(1).strip() if link else "", feed_date(name, pub.group(1) if pub else ""),
                " ".join(re.sub(r"<[^>]+>", " ", _html.unescape(lead.group(1))).split())[:LEAD] if lead else "")
    entries = []
    for m in itertools.islice(re.finditer(r"<item\b[^>]*>(.*?)</item>", xml, re.S), ENTRIES_MAX):
        e = m.group(1)
        entries.append(entry(e, re.search(r"<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>", e, re.S),
                             re.search(r"<pubDate>(.*?)</pubDate>", e) or
                             re.search(r"<(?:dc:date|(?:\w+:)?published)>(.*?)</", e)))         # 有的 RSS 不写 pubDate，写这两个
    if not entries:  # Atom
        for m in itertools.islice(re.finditer(r"<entry\b[^>]*>(.*?)</entry>", xml, re.S), ENTRIES_MAX):     # 有的 <entry> 带 xmlns、xml:lang
            e = m.group(1)
            entries.append(entry(e, re.search(r'<link[^>]*href="([^"]+)"', e),
                                 re.search(r"<(?:updated|published)>(.*?)</(?:updated|published)>", e)))
    return entries


def pick(name, sector, entries):
    """一路订阅源里挑出要记的。前 15 条过了标题闸就收；再往后的，还得是两天内发布、和 AI 有关的。"""
    out, cutoff = [], datetime.now(timezone.utc) - timedelta(hours=48)
    gated = name in GENERAL_NEWS_SOURCES or name in TECH_NEWS_SOURCES or name in WIDE_SOURCES
    for n, (title, u, dt, lead) in enumerate(entries):
        if "gnews" in name:
            lead = ""                              # 检索桥的导语只是一串链接
        if not (title and u.startswith("http")):
            continue
        if not rss_title_ok(name, title, lead):
            continue  # 和 AI 没关系、没点到所查的公司、股评模板：整条不要，不进台账
        if n >= ENTRIES and (name in FIRST_ONLY or not dt or dt < cutoff or not gated and not about_ai(plain(title), lead)):
            continue
        fresh = (dt is None) or (dt >= cutoff)  # 没给时间的保守放行，超过48h的历史条目不当大鱼
        score = 5 if fresh else 2
        if (name in WIDE_SOURCES or name in GENERAL_NEWS_SOURCES) and not HOT_WORDS.search(title):
            score = 2
        out.append({"src": "官方RSS", "sector": sector, "title": f"[{name}] " + " ".join(_INVISIBLE.sub("", title).split())[:300],
                    "url": u, "score": score,
                    "pub": dt.isoformat() if dt else None,  # 一定要带：后面按发布时间挑条目，没有时间的不收
                    "note": "" if name in GENERAL_NEWS_SOURCES else f"{name}官方" + ("" if fresh else "（历史条目）")})
    return out


feed_pages, feed_state = {}, {}      # 这一轮的订阅源：{网址: Page 或异常}，{名字: "" 或没拿到条目的原因}


def from_rss():
    out = []
    feeds = [f for f in RSS_FEEDS if f[0] not in DISABLED_SOURCES]
    feed_pages.clear(), feed_state.clear()
    for (name, url, sector), page in zip(feeds, fetch_all([f[1] for f in feeds], FEEDS_LIMIT)):
        feed_pages[url] = page
        if isinstance(page, Exception):
            print(f"  {name}RSS 失手:", page)
            feed_state[name] = str(getattr(page, "code", "") or getattr(page, "reason", "") or page)[:40]
            continue
        try:                                       # 一家的内容怪，只丢这一家
            entries = parse_feed(name, page.text)
            out += pick(name, sector, entries)
        except Exception as e:
            print(f"  {name}RSS 解析出错，跳过这一家:", repr(e)[:160])
            feed_state[name] = "解析出错"
            continue
        if not entries:
            print(f"  {name}RSS 打开了，没有条目")
        feed_state[name] = "" if entries else "没有条目"
    return out


def feed_report():
    """一句话说清这一轮订阅源的情况：打进日志，云端再写到运行页上，不用翻日志。返回有条目的是几路。"""
    miss = [f"{n}（{why}）" for n, why in feed_state.items() if why]
    good = len(feed_state) - len(miss)
    line = f"订阅源 {len(feed_state)} 路，{good} 路有条目" + (f"；{len(miss)} 路没拿到：{'、'.join(miss)}" if miss else "")
    print(line)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(line + "\n")
    return good


# 这个源把北京时间标成 GMT，减 8 小时才是真时刻。只在原串自己标着 GMT / UTC / Z / +0000 时减，哪天它改标 +0800，这里自动不动。
# last_round 靠 BEIJING_AS_GMT 这个名字认出哪些影子分支是修好以后抓的，别改名。
BEIJING_AS_GMT = ("InfoQ中国",)


def feed_date(name, s):
    """订阅源 name 里的发布时间 → UTC 时刻；认不出返回 None。"""
    dt = _parse_date(s)
    if dt and name in BEIJING_AS_GMT and re.search(r"(?:GMT|UTC|Z|[+-]00:?00)\s*$", s, re.I):
        try:
            dt -= timedelta(hours=8)
        except OverflowError:                      # 0001-01-01 这种占位的时间，等于没写
            return None
    return dt


def _parse_date(s):
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(s).astimezone(timezone.utc)
    except Exception:
        pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def from_official_html():
    out = []
    pages = fetch_all([url for _, url, _ in HTML_CHANNELS], PAGES_LIMIT)
    for (name, url, pat), page in zip(HTML_CHANNELS, pages):
        if isinstance(page, Exception):
            print(f"  {name}博客 失手:", page); continue
        links = []
        for m in re.finditer(pat, page.text):
            href = m.group(1)
            full = href if href.startswith("http") else urllib.parse.urljoin(url, href)
            links.append(full)
        for u in list(dict.fromkeys(links))[:8]:
            slug = u.rstrip("/").split("/")[-1][:60]
            out.append({"src": "官方博客", "title": f"[{name}] {slug}", "url": u,
                        "score": 5, "note": f"{name}博客更新"})
    return out


def from_org_releases():
    out = []
    for org in GH_ORGS:
        try:
            j = json.loads(http(f"https://api.github.com/orgs/{org}/releases?per_page=3", 20))
        except Exception as e:
            print(f"  {org} 的 Release 失手:", e); continue
        if not isinstance(j, list): continue
        for it in j:
            out.append({"src": "组织Release", "title": f"[{org}] {it.get('name') or it.get('tag_name','')}",
                        "url": it.get("html_url", ""), "score": 4,
                        "note": (it.get("body") or "")[:120]})
        time.sleep(0.4)
    return out


def from_x_official():
    """X 官方账号哨（可选）：借 Chrome 登录态扫 x.com 搜索，Chrome 没开就跳过"""
    out = []
    try:
        r = subprocess.run(["opencli", "browser", "x", "open",
                            f"https://x.com/search?q={x_query()}&f=live"],
                           capture_output=True, text=True, timeout=40)
        m = re.search(r'"page"\s*:\s*"([0-9A-F]+)"', r.stdout or "")
        if not m:
            print("  X官方哨: Chrome/会话不可用，跳过")
            return out
        time.sleep(7)
        js = ('(()=>{const arts=[...document.querySelectorAll("article")].slice(0,12);'
              'const rows=[];for(const a of arts){const t=a.innerText||"";if(t.length<15)continue;'
              'const tm=a.querySelector("time");rows.push({txt:t.slice(0,400),'
              'at:tm?tm.getAttribute("datetime"):"",u:tm&&tm.closest("a")?tm.closest("a").href:""})}'
              'return JSON.stringify(rows)})()')
        r2 = subprocess.run(["opencli", "browser", "x", "eval", "--tab", m.group(1), js],
                            capture_output=True, text=True, timeout=40)
        for line in (r2.stdout or "").splitlines():
            line = line.strip()
            if line.startswith('['):
                try:
                    rows = json.loads(line)
                except Exception:
                    continue
                for row in rows:
                    who = row["txt"].split("\n")[0].strip()[:24]
                    out.append({"src": "X官方哨", "title": f"@{who}: {row['txt'][:100]}",
                                "url": row.get("u") or "https://x.com", "score": 4,
                                "note": row.get("at", "")})
                break
    except Exception as e:
        print("  X官方哨 失手:", e)
    return out


def from_x_sample_file():
    """X 哨兵采样器输出读取——
    X采样器.py 跑出的 data/X样本.jsonl 转 signals 进台账。
    数据流：X采样器.py（浏览器抓 17 个 handle，超时硬杀）
    → data/X样本.jsonl → 本函数 → 雷达台账 items → 引擎。
    不重复抓 X（避免双源打架）；X样本.jsonl 由 cron/手跑定期刷新。"""
    out = []
    path = os.path.join(DATA, "X样本.jsonl")
    if not os.path.exists(path):
        print("  X样本.jsonl 不存在（先跑 X采样器.py）")
        return out
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                # row: {txt, links, at (ISO), url, handle}
                at = row.get("at", "")
                if not at:
                    continue
                try:
                    pub_dt = datetime.fromisoformat(at.replace("Z", "+00:00"))
                except Exception:
                    continue
                # 只取 24h 内（与 from_rss 一致宽域）
                if (datetime.now(timezone.utc) - pub_dt).total_seconds() > 48 * 3600:
                    continue
                # 标题：handle + txt 首行（≤120 字符）
                handle = row.get("handle", "x")
                first_line = (row.get("txt", "") or "").split("\n")[0].strip()[:120]
                if not first_line:
                    continue
                title = f"@{handle}: {first_line}"
                # URL：优先 row.url，再 row.links[0]
                url = row.get("url") or (row.get("links") or ["https://x.com"])[0]
                out.append({"src": "X官方哨", "sector": "AI",
                            "title": title, "url": url, "score": 4,
                            "note": first_line[:200],
                            "pub": pub_dt.isoformat()})
    except Exception as e:
        print("  X样本读取失手:", e)
    print(f"  X样本：{len(out)} 条（来自 data/X样本.jsonl）")
    return out


def from_wechat_mp():
    """公众号桥输出读取——
    公众号桥.py 跑出的 data/公众号样本.jsonl 转 signals 进台账。
    数据流：公众号桥.py（搜狗搜索元数据，硬频控 + 总时长封顶 + 失败冷却）
    → data/公众号样本.jsonl → 本函数 → 雷达台账 items → 引擎。
    只取搜索元数据，不批量抓正文（防搜狗封 IP 连带断 X 会话）。"""
    out = []
    path = os.path.join(DATA, "公众号样本.jsonl")
    if not os.path.exists(path):
        print("  公众号样本.jsonl 不存在（先跑 公众号桥.py）")
        return out
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                account = row.get("_account", "公众号")
                title = row.get("title", "").strip()
                url = row.get("url", "").strip()
                pub = row.get("pub")  # aware ISO or None
                if not (title and url):
                    continue
                # 24h 内优先
                if pub:
                    try:
                        pub_dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                        if (datetime.now(timezone.utc) - pub_dt).total_seconds() > 48 * 3600:
                            continue
                    except Exception:
                        pass
                note = (row.get("summary") or row.get("digest") or "")[:200]
                out.append({"src": "公众号", "sector": "AI中文",
                            "title": f"[{account}] {title}"[:200], "url": url, "score": 4,
                            "note": note, "pub": pub})
    except Exception as e:
        print("  公众号样本读取失手:", e)
    print(f"  公众号：{len(out)} 条（来自 data/公众号样本.jsonl）")
    return out


# ---------- 主流程 ----------
def main():
    global _route_end
    use_x = "--x" in sys.argv
    stamp = datetime.now()
    print(f"抢跑雷达开机 {stamp.strftime('%Y-%m-%d %H:%M')} use_x={use_x}")
    routes = [
        ("官方RSS", from_rss), ("官方博客", from_official_html),
        ("中国实验室", from_cn_labs), ("组织Release", from_org_releases),
        ("arXiv", from_arxiv), ("GitHub", from_github),
        ("HF全球", from_hf_global), ("HF Papers", from_hf_papers),
        ("HN", from_hn), ("X样本", from_x_sample_file),
        ("公众号", from_wechat_mp),
    ]
    if use_x:
        routes.append(("X官方哨", from_x_official))

    all_sigs = []
    for name, fn in routes:
        start = time.monotonic()
        _route_end = start + ROUTE_LIMIT
        try:
            got = fn()
        except Exception as e:                     # 一路出错只丢这一路
            print(f"  {name} 出错，跳过:", repr(e)[:200]); got = []
        print(f"  {name}: {len(got)} 条，{time.monotonic() - start:.0f} 秒")
        all_sigs += [{k: clean(v) if isinstance(v, str) else v for k, v in s.items()} for s in got]
    good, asked = feed_report(), sum(f[0] not in DISABLED_SOURCES for f in RSS_FEEDS)
    if not all_sigs or good * 3 < asked:           # 抓残了就报错收场，别拿它顶掉上一轮好的结果
        sys.exit(f"订阅源 {asked} 路只有 {good} 路有条目，不到三分之一，多半是断网或者被挡了。这一轮不算，台账没动。")

    # 社区源质量门槛：低热度的社区帖降权
    for s in all_sigs:
        if s["src"] == "GitHub代码":
            m = re.search(r"★(\d+)", s.get("note", ""))
            if m and int(m.group(1)) < 50:
                s["score"] -= 1
        elif s["src"] == "HN热议":
            m = re.search(r"(\d+)分", s.get("note", ""))
            if m and int(m.group(1)) < 30:
                s["score"] -= 1

    ledger, texts = load_ledger(), {}
    if os.environ.get("AI_RADAR_CI") == "1":
        book, texts = last_round()
        for part in ("seen", "items"):             # 两边都有的，以手上这份为准
            ledger[part] = {**book.get(part, {}), **ledger[part]}
    told = {story_key(v.get("title"), v.get("url")) for v in ledger["items"].values()}
    fresh, again = [], 0
    for s in sorted(all_sigs, key=lambda s: is_gnews(s.get("url"))):      # 直达原文的先记
        story = story_key(s["title"], s.get("url"))
        if story and story in told and is_gnews(s.get("url")) and ledger_key(s["url"]) not in ledger["seen"]:
            again += 1                             # 同一篇已经有了。Google 每次给的网址都不一样，光看网址认不出来
            continue
        if s.get("url") and mark(ledger, s):
            told.add(story)
            # 大鱼加分：官方通道 + 发布级关键词
            if s["src"] in OFFICIAL_SRC and BIG_RE.search(s["title"] + " " + s.get("note", "")):
                s["score"] += 4
                s["big"] = True
            fresh.append(s)
    print(f"去重后新信号 {len(fresh)} 条" + (f"；另有 {again} 条 Google 链接和已有的是同一篇，没记" if again else ""))
    fresh.sort(key=lambda x: -x["score"])

    os.makedirs(OUTDIR, exist_ok=True)
    day_path = os.path.join(OUTDIR, stamp.strftime("%Y-%m-%d.md"))
    with open(day_path, "a", encoding="utf-8") as f:
        f.write(f"\n## 🕐 {stamp.strftime('%H:%M')} 这一轮（新信号 {len(fresh)} 条）\n\n")
        for s in fresh[:30]:
            tag = " 🐟大鱼" if (s.get("big") and s["score"] >= 9) else (" ·候选" if s.get("big") else "")
            f.write(f"- 【{s['src']}】{s['title'][:100]}{tag}\n  {s['url']}\n")
    keep = page_keys() if max(len(ledger["seen"]), len(ledger["items"])) > LEDGER_MAX else None
    if keep is not None:                           # 这一轮还看得见的也留着：删了下一轮又会当成新条目
        keep |= {ledger_key(s["url"]) for s in all_sigs if s.get("url")}
        ledger["seen"], ledger["items"] = trim(ledger["seen"], keep), trim(ledger["items"], keep)
    save_json(LEDGER, ledger)
    # 摘要抓取器接着用：订阅源的原文（省得同一个网址一轮下载两遍）和上一轮的摘要缓存。它用完就删
    save_json(os.path.join(DATA, HANDOVER), {"when": time.time(), "cache": texts,
                                             "pages": {u: p if isinstance(p, Page) else str(p) for u, p in feed_pages.items()}})

    bigs_now = [s for s in fresh if s.get("big") and s["score"] >= 9]
    # 大鱼台账：逮到就记，快照取近 24h（防"早先逮到本轮丢"）
    biglog_path = os.path.join(DATA, "大鱼.json")
    biglog = []
    if os.path.exists(biglog_path):
        try:
            biglog = json.load(open(biglog_path, encoding="utf-8"))
        except Exception:
            biglog = []
    day_ago = (datetime.now() - timedelta(hours=24)).isoformat(timespec="seconds")
    for s in bigs_now:
        biglog.append({"title": s["title"], "src": s["src"], "url": s["url"],
                       "note": s.get("note", "")[:150], "score": s["score"],
                       "when": datetime.now().isoformat(timespec="seconds")})
    seen_urls = set()
    biglog = [b for b in biglog if b["when"] >= day_ago and not (b["url"] in seen_urls or seen_urls.add(b["url"]))]
    biglog.sort(key=lambda b: (-b.get("score", 0), b["when"]))
    os.makedirs(DATA, exist_ok=True)
    json.dump(biglog, open(biglog_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    bigs = biglog[:12]
    if bigs:
        # 快照模式：每次重写，只留当前最值得抢的 ≤12 条，避免洪水
        with open(TODAY_FISH, "w", encoding="utf-8") as f:
            f.write(f"# 🐟 今日可抢发（{stamp.strftime('%Y-%m-%d %H:%M')} 快照，近24h共 {len(bigs)} 条）\n")
            f.write("> 只列官方通道的发布级信号。抢发口诀：官方原文→一句人话→为什么值得看→链接。\n\n")
            for s in bigs:
                f.write(f"### {s['title'][:120]}\n- 信源: {s['src']} | 分数 {s.get('score',0)} | {str(s.get('when',''))[11:16]}\n- 链接: {s['url']}\n- 备注: {s.get('note','')[:150]}\n\n")
        print(f"🐟 大鱼快照 {len(bigs)} 条（本轮新增{len(bigs_now)}）→ {TODAY_FISH}")
    print(f"草稿已追加: {day_path}")
    if os.environ.get("AI_RADAR_CI") == "1":
        print("CI 模式：不刷新本机面板")
    else:
        try:  # 顺手刷新可视化面板（失败不影响雷达）
            subprocess.run([sys.executable, os.path.join(BASE, "面板生成器.py")], timeout=30)
        except Exception as e:
            print("  面板刷新失手:", e)


if __name__ == "__main__":
    main()
