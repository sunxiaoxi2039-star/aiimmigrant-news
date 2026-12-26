/* 数据包里没有、版面又需要的几句话。只放在这里，三种语言写齐。 */
window.WORTE = {
  ende: { zh: '（本期完）', de: '(Ende der Ausgabe)', en: '(End of this edition)' },
  weg: { zh: '这条已经不在今天的清单里了，到往期里找找。', de: 'Diese Meldung steht nicht mehr in der heutigen Ausgabe. Schau mal im Archiv.', en: 'This story isn’t in today’s edition any more. Try the archive.' },
  naechste: { zh: '下一条', de: 'Nächste Meldung', en: 'Next story' },
  /* 今天：没全展开时的收尾。n 已经摆出来几条，m 还收着几条 */
  bishier: { zh: '看完 {n} 条了，还有 {m} 条收在这里。', de: '{n} Meldungen sind geschafft, {m} weitere liegen hier bereit.', en: 'That’s {n} stories done. {m} more are waiting here.' },
  /* 头条旁边：它为什么在这儿 */
  gewaehlt: { zh: '编辑挑的头条', de: 'Unsere Wahl', en: 'Editor’s pick' },
  /* 欧洲：数字旁边的时间。zahlen 是一到七，照 daten.js 的 fenster_stunden 取 */
  umfang: { zh: '最近{zeit}，{n} 条', de: 'Letzte {zeit}: {n} Meldungen', en: 'Past {zeit}: {n} stories' },
  tage: { zh: '{n}天', de: '{n} Tage', en: '{n} days' },
  stunden: { zh: ' {n} 小时', de: '{n} Stunden', en: '{n} hours' },
  zahlen: { zh: '一 两 三 四 五 六 七', de: 'ein zwei drei vier fünf sechs sieben', en: 'one two three four five six seven' },
  /* 热度：大标题（没有降的那天用 fazit1）、报得最多的一条、图上面那行说明、图下面的注脚、念给读屏的一行。
     题材名只当名词摆着，不让它带动词：单数、复数、带 & 的都通 */
  fazit: { zh: '{a}最热，{b}转凉', de: 'Am heißesten: {a}. Abgekühlt: {b}.', en: 'Hottest: {a}. Cooling off: {b}.' },
  fazit1: { zh: '{a}最热', de: 'Am heißesten: {a}', en: 'Hottest: {a}' },
  spitze: { zh: '{thema}最热：{n} 家里 {a} 家在写，昨天是 {m} 家里 {b} 家。', de: 'Ganz vorn: {thema}. {a} von {n} Medien schreiben darüber, gestern waren es {b} von {m}.', en: 'Hottest topic: {thema}. {a} of {n} outlets are writing about it, yesterday it was {b} of {m}.' },
  erster: { zh: '报得最多的一条', de: 'Am meisten berichtet', en: 'Most reported' },
  achse: { zh: '从昨天到今天，写 AI 的来源里有百分之几在写它', de: 'Gestern → heute: So viel Prozent der KI-Quellen schreiben darüber', en: 'Yesterday → today: % of AI sources covering it' },
  woche: { zh: '最近七天，每天每个话题有多热', de: 'Sieben Tage, Thema für Thema', en: 'Seven days, topic by topic' },
  siebentage: { zh: '最近七天', de: 'Sieben Tage', en: 'Seven days' },
  duenn: { zh: '虚线：来源少', de: 'gestrichelt: wenige Quellen', en: 'dashed: few sources' },
  leer: { zh: '没有专门写的', de: 'kein eigenes Thema', en: 'no dedicated stories' },
  vonbis: { zh: '昨天 {a}%，今天 {b}%', de: 'gestern {a} %, heute {b} %', en: '{a}% yesterday, {b}% today' },
  gestern: { zh: '昨天 {n}%', de: 'gestern {n} %', en: '{n}% yesterday' },
  /* 手机上的提示词纸条：点开看全文 */
  ganz: { zh: '看全文', de: 'Ganz lesen', en: 'Read it all' },
  zusammen: ['普华永道', '托管商', '录音机', '核试验', '无人出租车', '出租车', '试验场', '产业链', '威士忌', '黄仁勋', '智能体', '机器人', '辅助驾驶', '英伟达', '数学题', '应急团队', '著作权', '口播稿', '平安夜', '中小企业', '投资人', '十二岁', '三句话', '说明书', '数字部长', '算法专家', '科研助手', '测试用例', '立体声', '音轨', '训练数据', '政府机关', '真正管用', '美国老板', '一份研究', '研究资助',
    '芯片', '谷歌', '微软', '苹果', '特斯拉', '开源', '乐理', '模型', '大模型', '算力', '数据中心', '自动驾驶', '人工智能', '欧盟', '融资', '裁员', '上市', '监管', '版权', '隐私', '大品牌', '海关', '稀土', '攻破', '筛掉', '拒答', '填空题', '成品', '提示词', '工作流']  /* 换行时不许拆开的词，随时能加 */
};
