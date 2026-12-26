/* 现有的木头玩具，按话题分好。架子和海报都从这里挑。每个话题第一件是它的「本尊」，后面的是以前给新闻画的。
   以后不再每天画新的；真添了一张，在它的话题后面加上名字就行。 */
window.ZEUG = {
  thema: {
    modelle: ['gpt-ada'],
    agenten: ['anthropic-agenten', 'claude-code-windows', 'boxbox', 'faz-zehn-agenten', 'claude-code-erfinder'],
    chips: ['us-chipgesetz', 'sigmastar-chips', 'megaspeed-singapur', 'gemini-helium', 'nvidia-kettenrisiko', 'openai-eim-1', 'nvidia-notfallteam'],
    roboter: ['embodied-start-up', 'unitree-openai', 'knr-super-humanoid', 'nvidia-drohnen'],
    recht: ['recht-hammer', 'recht-waage', 'openai-us-behoerde', 'vg-duesseldorf-ki-antraege', 'italien-google-microsoft'],
    eu: ['europa-zwischen-usa-china', 'wildberger-space-invaders'],
    geld: ['milliarden-ohne-nachfrage', 'aufsteiger-branchen', 'bitcoin-anthropic-studie', 'pwc-nvidia'],
    arbeit: ['arbeit-karton', 'arbeit-werkzeug', 'junior-entwickler', 'karte-chefetage', 'karte-mittelstand'],
    opensource: ['gemjam'],
    sicherheit: ['gpt-6-2-cyber', 'jahr-der-warnungen', 'ki-selbstverbesserung', 'ki-angriffswerkzeuge', 'datenschutz-ki-flut', 'register-ki-angst', 'anthropic-trainingsdaten', 'meta-brille-niederlande'],
    medizin: ['china-wirkstoffe'],
    bildung: ['bildung-buecher', 'prompt-tipps-2026', 'karte-kinderleicht', 'mathe-boykott', 'claude-mathe-sperre'],
    medien: ['karte-video-themen', 'korea-ki-songs', 'chatgpt-tonspuren', 'karte-sprechtext', 'heise-ki-redaktion', 'ki-spiel-steam', 'ki-inhalte-ablehnung'],
    auto: ['robotaxi-berlin', 'ki-testfaelle-auto', 'tesla-klage', 'simulierte-meilen'],
    forschung: ['anthropic-foerderung', 'fili-forschungsagent'],
    china: ['liu-zhiyuan-2027', 'shanghai-token', 'hardware-simulation', 'karte-china-blick', 'claude-chinesisch'],
    marketing: ['agentendatei-vorwurf', 'gemini-werbebudget', 'google-ki-suche-werbung', 'ki-sichtbarkeit']
  },
  sonst: ['karte-quellenvergleich', 'karte-morgenbriefing', 'heise-ki-redaktion'],   /* 不知道什么话题时 */
  farben: { rot: ['#b9331f', '#fffdf7', '#fbd9d0'], blau: ['#2b57ad', '#fffdf7', '#d8e3f8'], gelb: ['#f2b632', '#17262d', '#3f3416'], gruen: ['#2a6852', '#fffdf7', '#d3eade'], orange: ['#e2813a', '#17262d', '#33210f'], tinte: ['#17262d', '#fffdf7', '#cbd8da'] },   /* 积木色：底、字、次要的字，和 haus.css 里一样 */
  farbe: function (thema) { var i = window.DATEN.themen.map(function (x) { return x.id; }).indexOf(thema); return ['rot', 'blau', 'gelb', 'gruen', 'orange', 'tinte'][(i < 0 ? 5 : i) % 6]; },
  da: function (n) { return !!n && window.BILDER.da.indexOf(n) >= 0; },
  bild: function (m) { /* 海报上放哪件：这条新闻有自己的画就用它，没有就用话题的本尊 */ if (this.da(m.id)) return m.id; var l = [{ marketing: 'ki-sichtbarkeit', opensource: 'boxbox' }[m.thema]].concat(this.thema[m.thema] || this.sonst).filter(this.da);  /* 价签像促销，琴键单看不好懂：海报上换一件 */ return l[0] || ''; },
  pfad: function (n, nacht, klein) { return ((window.OPTIONEN || {}).wurzel || '') + 'bilder/' + (nacht ? 'nacht' : 'tag') + '/' + (klein && (window.BILDER.klein || []).indexOf(n) >= 0 ? 'klein/' : '') + n + (!klein && window.BILDER.gross && window.BILDER.gross[n] ? '-gross' : '') + '.avif'; }
};
