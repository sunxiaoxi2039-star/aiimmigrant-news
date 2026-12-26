# 生成器

静态站生成器：读 `../data/精选库.json`（相对本目录），渲染整个站点到发布仓根。纯 Python 标准库，零依赖。

## 用法

```bash
# 正式构建（默认读 <发布仓>/data/精选库.json，输出到 <发布仓>/）
/opt/homebrew/bin/python3 generator/build.py

# 试跑（自定义数据源 + 输出目录，不碰发布仓）
/opt/homebrew/bin/python3 generator/build.py /tmp/seed.json /tmp/testsite
```

## 产物

| 文件 | 说明 |
|---|---|
| `index.html` | 首页：数据内嵌为 `<script id="seed-data" type="application/json">`，由 `assets/app.js` 客户端渲染 |
| `about.html` | 关于 / 免责 / 纠错 / AI 辅助标注 |
| `404.html` | 回首页 |
| `assets/style.css` | 移动端优先样式（375px 起步，桌面为加宽版） |
| `assets/app.js` | 双视图 / 分类筛选 / 按天分组（UTC→UTC+8）/ 卡片展开 / 页脚新鲜度 |

## Review 版块（review.py）

把读过的好文章处理成「看得懂、能复制、有结果」的页面。首页只放最新一篇，`llms.txt` 里列出全部，这两处 `build.py` 每次构建都会带上；列表页和文章页由下面这条命令生成，日常新闻发布不碰它们。

```bash
python3 generator/review.py                    # 生成 review/ 下的页面，并核对两处白名单
python3 generator/review.py /tmp/rv --og       # 试看；--og 另外写出三张 1200×630 的分享图底稿 og-*.html，用浏览器截成 png
```

**加一篇：**

1. 建 `generator/review/<slug>/`，放三份正文 `zh.html`、`de.html`、`en.html`，照第一篇的样子写。
2. 给读者复制的东西放 `copy/`，一样一个文件。拿这份原样去跑，输出原样放 `runs/`。正文用 `<!--copy …-->`、`<!--run …-->` 取，写法见 `review.py` 里的说明。
3. 在 `review.py` 的 `ARTICLES` 最前面加一条，照第一篇把字段写全：标题、一句话、日期、阅读分钟、能复制几样、随页文件（`files`）、小图上的两个数（`figure`，少了它命令会停，首页也不出 Review 块）。有 Skill 就写上名字，命令会把 `copy/skill.<语言>.md` 打成能直接上传的 ZIP。
4. 分享图截好放 `review/<slug>/og-<语言>.png`。
5. `.gitignore` 和 `.github/workflows/pages-deploy.yml` 的 LIST 各放行一次。漏了，第 1 条命令会报出来。
6. 首页的块会在下一次日常发布时自动换成新的一篇。等不及就在仓根跑 `python3 generator/extras.py`。别直接跑 `build.py`：它找不到往期和信源两份旁文件，往期会少掉一半，`api/v1/sources.json` 会变成空的。

**每篇都要有：** 第一屏一个钩子；一张不解释也看得懂的图；提示词、Skill、工作流各带一键复制和真跑结果；原文讲的是素材，有案例就补上；文末写清来源和没核实的地方。只短引原句，不转载、不整篇转述。

## 外围件（extras.py）

`build.py` 每次构建都会带上，一件写坏了只少那一件，不拦当天的新闻。

```bash
python3 generator/extras.py            # 整站重新生成到仓里（往期和信源两份旁文件自动备齐），再核对三处放行名单
python3 generator/extras.py --check    # 只核对名单
```

| 文件 | 说明 |
|---|---|
| `api/v1/search.json`、`api/v1/search/01…12.json` | 往期索引，给搜索用。字段：`i` id，`d` 日期（柏林日），`r` 栏目键，`s` 来源，`u` 原文网址，`de` `en` `zh` 三语标题（缺译就没有那个键，另给 `o` 原题）。超过 400 KB 时最近几个月留在主文件，更早的按月份进十二个小文件，`parts` 写明哪几个有东西 |
| `sitemap.xml`、`robots.txt` | 每一页、每种语言 |
| `og/*.png` | 分享图。`home.png` 每天跟头条换。要本机有 Chrome 和中文字体；没有就沿用上一张，日志里有警告。找不到浏览器时用 `AI_NEWS_BROWSER=路径` 指定 |
| `feed-de/en/zh.xml`、`feed-marketing.xml` | RSS。老地址 `feed.xml` 由 `build.py` 生成 |
| `answers/*.txt` | 给 AI 读的今天、热度、欧洲 |
| `skill/` | `SKILL.md` 手写，压缩包自动打 |
| `manifest.webmanifest`、`icons/*.png` | 加到手机桌面 |
| `updates/` | 更新日志，内容在 `data/更新日志.json` |

**加一个要上线的文件：** `引擎/发布链.py` 的 `LIVE_FILES`、`pages-deploy.yml` 的 LIST、`.gitignore` 各写一行，漏了 `--check` 会报。
首页头版挑哪几条，`app.js` 的 `pickFront` 和 `extras.py` 的 `pick_front` 是同一套规则，改一边要改另一边。

## 改名 / 改品牌

站名、标语、域名、纠错链接等全部集中在 `build.py` 顶部 `CONFIG` 字典，改一处后重新构建即可。

## 数据契约

见项目根《建站规格书》。要点：`items[]` 每条须有 `url` 且 `title_zh`/`title_src` 至少一项非空（两者皆缺构建时丢弃并告警）；标题回退链 `title_zh → title_src（降级样式+「原文题」小标）→ 不渲染`；时间字段一律 UTC，页面统一按北京时间（UTC+8）显示。

数据文件不存在或不可解析时构建直接失败（exit 2）；空态发布可先写入 `{"generated_at_utc":"<当前UTC>","items":[]}`。
