# AI 资讯站 · 发布仓

给中文读者的 AI 时间线：从上百条原始信息里，用「模型打五维分 + 代码算总分」的透明规则精选出真正值得看的几条。

- 站点：https://news.aiimmigrant.de
- 本仓只放**对外可见**的静态站点与生成器，白名单 `.gitignore` 默认挡一切、逐个放行
- 内容 = 三语标题 + ≤3 句摘要 + 原文直链，永不全文托管原文；「快讯」那一块只有原文标题和链接（见下）
- 生成器从 `data/精选库.json`（引擎产出）渲染静态页

## 本地结构

```
index.html      首页（时间线）
about.html      关于/免责/纠错/AI 辅助标注
data/           精选库 JSON 快照 + CI 状态件（台账/缓存，见下）
generator/      网站生成器 v2
引擎/           引擎仓内副本（十件，见下「同步纪律」）
雷达/           抢跑雷达 + 单元测试
快讯/           快讯 + 认同一件事 + 单元测试（见下「快讯」）
CNAME           news.aiimmigrant.de
.github/        Actions workflow + CI_MODE 模式开关
```

## 再生成

```bash
/opt/homebrew/bin/python3 generator/build.py
```

署名：本仓 Mac 侧提交由 ZCode（ZCode <zcode@pipeline.local>）经 agent-git wrapper 完成；GitHub Actions 内由 `github-actions[bot]`（Actions 自身主体）提交，台账 `author`/`trigger` 字段分账。

## GitHub Actions 云端化（Phase 1 影子期，2026-09-21 Fable 有条件 GO）

目标：Mac 关机时网站仍自动更新。当前模式看 `.github/CI_MODE`（内容一行 `shadow` 或 `live`）——
shadow = 只推 `ci/shadow-<ts>` 分支 + 开 PR，**不碰 main**；切 live = 改这一行一个 commit。

- 触发：`workflow_dispatch` 手动 + cron 每 6 小时（`17 */6 * * *`，影子期节奏，Phase 2 再议）
- 链路：雷达（纯 RSS/HTML 零凭据）→ 摘要 → 引擎（条件）→ 发布链五门禁原样 → 影子 PR
- 时限：一次任务最多 50 分钟。来源再多、几家同时没反应，雷达也最多 20 分钟，摘要最多 5 分钟，
  到点就带着已经抓到的往下走（时限写在 `雷达/抢跑雷达.py` 的「抓网页」一节）
- 接上一轮：每一轮都从 main 起头，雷达会先把最新那条 `ci/shadow-*` 的台账和摘要缓存并进来再抓，
  所以最新一条影子里就有前几轮的全部条目。取不下来就照常从 main 起头。哪一轮的数据坏了，删掉那条影子分支，
  下一轮就不会接着它
- 合并前想先用真网络试一轮（shadow 模式下）：在 Actions 里点 Run workflow，分支选自己那条。照常出一条影子分支，main 不动
- 抓残了不算数：有条目的订阅源不到三分之一，这一轮就报错停下，不推，上一轮的影子分支留着
- 看结果：运行页的 Summary 里有一句「订阅源 N 路，X 路有条目；Y 路没拿到：名字（原因）」。
  连着两三轮都在「没拿到」里的，查网址；还是 403 或者空的，放进 `雷达/抢跑雷达.py` 的 `DISABLED_SOURCES`
- **烧钱纪律**：DeepSeek 是按量付费。**影子期不配 Secret**——引擎层在 workflow 里 SKIP（打印
  三步指引退出 0），零双烧。Phase 2 切 live 前须按实账单报价（近 3 天日均 ÷ 轮数）并经站主点头。
- **配 Secret 三步**（Phase 2 时才做）：① 仓库页 Settings → Secrets and variables → Actions →
  New secret ② Name 填 `DEEPSEEK_API_KEY`，Value 粘 DeepSeek 平台的 API key ③ 保存后手动
  Run workflow 验证引擎层变绿。
- **CI 不做回滚**：`--revert` 只在 Mac 上做（发布链 revert 硬编码 agent-git/ZCode 署名）。
- 通知：Actions 自带失败邮件，不接新服务。

## 快讯

一天多次，自动把新消息的**标题**放上网：原文标题、来源真名、国家、语言、发布时间、题材、原文链接、几家在报。
不写摘要，不翻译，不用模型，不用密钥，**上网之前没有人过目**。放在首页最上面的「最新 · 欧洲」和 `api/v1/live.json`、`api/v1/live.xml`。

**开关**是 `live-data` 分支里的 `开关.txt`。没有这个分支就当「停」，所以合并进 main 以后不会自己开。

| 要做的 | 命令 |
|---|---|
| 开 | `gh workflow run live.yml -f action=开` |
| 停：不再抓，网上那一块清空。72 小时以内收过的还存着，再开会接着放 | `gh workflow run live.yml -f action=停` |
| 退回：撤下最近一批，以后也不再收，开关不动 | `gh workflow run live.yml -f action=退回` |
| 撤下一条，以后也不再收 | `gh workflow run live.yml -f action=撤下 -f url=原文网址` |
| 清空：把数据分支的历史重开一遍，旧标题不留在里面；开关和撤下的名单照旧 | `gh workflow run live.yml -f action=清空` |
| 看现在该在网上的 | `python3 快讯/快讯.py 看` |

在网页上点也一样：Actions → live → Run workflow。

- **看颜色**：停、退回、撤下、清空都会叫一次部署，再守着网上看，最多 12 分钟；看见真变了才变绿，等不到就变红。
  填了网址、动作却没选「撤下」，变红，什么都不动
- **备用刹车**（上面那些点了没用的时候）：在 GitHub 网页上打开 `live-data` 分支的 `开关.txt`，第一行改成「停」，存下；
  再点 Actions → pages-deploy → Run workflow。跑完打开 `api/v1/live.json`，`status` 是 `paused` 就是停住了
- **撤下的不会自己回来**：名单在 `live-data` 的 `撤下.json`，只存指纹（网址、哪家＋文章编号、标题各一个）和日期，不过期；来源改了标题、网址跟着变，也认得。
  几家都在报的，撤的是挂在外头的那一条，别家那几条一起撤。**别手动删掉 `live-data` 分支**：名单只在那儿，删了就全忘了
- **去掉旧标题**：撤下只管网上。`live-data` 从前的提交里还留着那条标题，要去掉就点「清空」。这是全仓唯一一处强推，只推这一个数据分支，
  别人刚推过就不推。推完以后，旧提交还可能凭编号从 GitHub 的缓存、别人的克隆和 fork 里翻出来，
  GitHub 只帮忙清密钥一类的东西（见 GitHub 文档 [Removing sensitive data from a repository](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)）。运行记录里不写标题，只写编号、哪家、几点
- **怎么拼**：`live.yml` 排的是每小时一次，GitHub 的定时常常晚到、漏跑，隔上三四个小时是常事。条目写进 `live-data` 分支，不往 main 提交；
  有新的、改了标题的、不该再挂的，才叫 `pages-deploy` 一次，一小时最多一次。`pages-deploy` 每次部署，不管是谁叫的，都把 main 的页面和 `live-data` 里最新的条目拼在一起，
  所以和每天的正式稿互不覆盖。快讯那一步出错不挡部署，网上顶多少了那一块
- **对别人的网站**：一家一小时最多问一次，带上次的 ETag，要压缩过的，报上本站网址；失败不重试；让转到别家网站或者内网地址去的不跟；明说不给的（403、429 等）歇 2 小时起，越歇越久。
  `news-pipeline` 里的雷达每一轮也会问同样这 37 家，一家一两次，是另算的
- **放什么**：标题里说了 AI，或者标题没写、说的却是 AI 圈的大事（英伟达收购案、欧洲的无人出租车、有名有姓的几家公司，见 `NAMES`）；
  时间说得准、在 72 小时以内。广告、活动、招聘、博彩、优惠、荐股、汇总和滚动页、攻略清单测评、软文口号、重复的都不放，一家最多 10 条。
  规则和来源都在 `快讯/快讯.py` 开头，来源的网址在雷达的 `RSS_FEEDS`
- **同一件事**：同一种语言只留一条，别家记在「几家在报」里；几种语言各报一条的，`event` 写成同一个，首页只放读者那种语言的一条。
  怎么认在 `快讯/同一件事.py` 开头，不用模型，只数词；词平时有多常见存在 `快讯/词频.json`，改过词表以后跑一遍 `python3 快讯/同一件事.py` 重数。
  认不准的宁可多挂一条：只差公司名、地名、数字的不并
- **首页那一块**：先放标题真讲欧洲的，不够再拿欧洲媒体的别的消息补，法语、西班牙语的让德语、英语的先上；一家最多两条，最多八条，手机上三条。
  部署时把底稿写进 `assets/live-data.js`，页面一读到就画好，下面的头条不会被顶得跳一下
- **刚开的头三天**：每天看一眼 `python3 快讯/快讯.py 看`，随手抽 20 条。规则是照着旧新闻写的，新花样还会漏
- **自己会停**：连着三次没更新成（来源答上来的不到一半、程序出错都算；部署没生效先重叫一次，还没好才算），或者一次多出异常多的条目，
  就把开关拨到「停」、清空网上那一块，那次运行变红，运行页上写着原因。「异常多」是超过 30 + 12 × 距上次成功的小时数。
  一家一次超过 25 条的，只丢这一家的这一批，14 天内不收，别家照常
- **数据分支里的文件坏了**：开着就一条不放、运行变红；点一次「停」或者「开」，它会从历史里换回最后一份好的
- **拆掉首页那一块**：去掉 `generator/build.py` 里引 `assets/live-data.js` 和 `assets/live.js` 的那两行，重新生成
- 改完跑 `python3 快讯/单元测试.py`，不连外网

### 有人报错、要求撤下

- 写在哪儿：关于页的 [「最新」那一节](https://news.aiimmigrant.de/about.html#live)，中德英三种。请求寄到 Impressum 里的邮箱，或者开 issue，都由站主收
- 多久处理：没有值班，关于页上写的是「尽快看，不承诺几小时以内」。确认以后点「撤下」，网上一般一刻钟内就没有了，同一篇不会再收
- 对方要的是整家都别收：在 `快讯/快讯.py` 的 `SOURCES` 里去掉那一行，推上 main。部署完，这家的条目就都不在网上了，以后也不再问它

### 德国法上没把握的地方

不是法律意见，2026-12 查的。法条原文没能打开，依据是搜索摘要和判决的转载。

- **标题算不算「很短的摘录」**：[§ 87g UrhG](https://www.gesetze-im-internet.de/urhg/__87g.html) 第 2 款说，链接、单个的词和很短的摘录不归报刊出版者管，没写多短算短。
  旧法那时候，专利商标局的仲裁处 2015 年[提过 7 个词](https://www.computerwoche.de/article/2726252/schiedsstelle-haelt-snippet-tarif-der-vg-media-fuer-nicht-angemessen.html)，[两边都没答应](https://www.evangelisch.de/inhalte/127792/28-10-2015/verlage-und-google-lehnen-kompromiss-ab)。
  快讯是整条标题照放：抽过 52 条真标题，44 条超过 7 个词，中位数 11，最多 19。没找到说清楚标题能放多长的判决。这部法 2026 年 5 月又改过一次，动没动这一条没查到
- **知道了就要管**：联邦最高法院 2012-03-27 的判决 [VI ZR 144/11](https://rewis.io/urteile/urteil/hok-27-03-2012-vi-zr-14411/) 说的是用 RSS 转别家新闻的门户：不必事先一条条审，
  但知道哪一条侵权以后就要负责，还要防止再犯。所以撤下要快，撤下的名单不过期
- **各家的订阅源许不许这么用**：没查全。只看到《金融时报》[很早以前的条款](https://webarchive.library.unt.edu/web/20120926202712/http://www.ft.com/servicestools/help/terms)写着限个人使用；
  heise、tagesschau、SPIEGEL、SZ、F.A.Z.、Le Monde、El País 的没查到。对方来信不让用，就先撤再说

## 状态文件与体积上界（M6）

| 文件 | 上界规则 |
|---|---|
| data/雷达/抢跑台账.json | seen/items 各 8000 条封顶，从最旧的删；页面上在用的、这一轮还看得见的不删。封顶只管影子分支：并进 main 那一步不裁，main 上的这份会一直长，每月 10 到 15 MB，三四个月到 50 MB |
| data/引擎产物/摘要缓存.json | 只留雷达收下、三天内发布的条目，三天没再收到就清掉；后来接的大报和博客每条最多 200 个字符（名单见 摘要抓取器.py 的 SHORT_NAMES） |
| data/引擎产物/页面正文缓存.json | 条目按 fetched_at 48h TTL 剪枝（落盘前） |
| data/引擎产物/发布-台账.jsonl / 告警-日志.jsonl | 追加型小台账，月度复盘 |
| `live-data` 分支的 条目.json / 状态.json / 撤下.json | 条目只留五天，见过的记 14 天；人撤下的只记指纹，一直留着。一次跑一两个提交，不进 main，每小时都准点跑、每次三条新的，一年大约长 65 MB，五条的话 90 MB；实际跑得稀，会少一些。嫌大就点「清空」，历史重开，撤下的名单还在；别手动删分支 |

## 同步纪律（防双份漂移）

- **引擎**：Mac 原件在 `ZCodeProject/AI资讯站/引擎/`。改原件必须同步本仓 `引擎/` 副本（十件：
  管线/共用/加工层/去重器/摘要抓取器/正文抽取器/大厂通道/发布链/翻译层/scoring.zh+de.json）。
  Phase 2 后建议以本仓为源。
- **雷达**：改完跑 `python3 雷达/单元测试.py`，不到一分钟。只用本机起的假网站，不连外网；
  摘要抓取器、去重器、网站生成器里跟来源有关的地方也一起测。
