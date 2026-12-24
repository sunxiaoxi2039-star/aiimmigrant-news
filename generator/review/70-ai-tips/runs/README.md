# 试跑存档 / Testläufe / Test runs

页面上的结果都从这里取，不手抄。2026-12-24 用 Claude 命令行版跑，系统提示词只有一句 "You are a helpful assistant."，不带工具，不带别的上下文。

**DE:** Alle Ergebnisse auf der Seite stammen unverändert aus diesen Dateien. Getestet am 24.12.2026 mit Claude in der Kommandozeile, ohne Werkzeuge und ohne weiteren Kontext. Die Zahl im Dateinamen ist der Durchlauf, `a` und `b` sind zwei kleinere Claude-Modelle, `.in.txt` ist das, was wir geschrieben haben. Die übrigen Eingaben liegen in `../copy/`.

**EN:** Every result on the page comes from these files, unchanged. Tested on 24 December 2026 with Claude on the command line, without tools or any other context. The number in a file name is the run, `a` and `b` are two smaller Claude models, `.in.txt` is what we wrote. All other inputs are in `../copy/`.

- `mail-short.*`、`mail.*`：一句话版、四行版，各语言各 3 次。页面放第 1 次。
- `mail-short.<语言>.a / .b`、`mail.<语言>.a / .b`：同样两段话，各发给另外两个更小的 Claude 型号一次，只为看换个型号结论还在不在。空格只数邮件本身：一句话版中文 16、15，德文 16、14，英文 10、9；四行版 6 次都是 0。
- `mail-in-german.zh.*`：中文提示词的「要」那行加一句「用德语写」，试了 2 次，都回一封德文信，0 个空。
- `blank-notice.*`、`blank-reply.*`：空白版各填两样东西（放假通知、回客人的话），各 1 次，都是 0 个空。页面放的是放假通知。
- `skill.*`：把 `../copy/skill.<语言>.md` 真装成 Skill，再说 `../copy/sofa.<语言>.txt` 那句话，它自己触发。
- `skill-paste.*`：不装，把同一份 Skill 和同一句话一起贴进一个新对话。三种语言都照着做了：先列任务单，再写广告，最后核对。
- `wf.<语言>.2–4`：工作流第 2 到 4 步。`wf.<语言>.3.in.txt` 是我们在第 3 步给的原话。第 1 步的输出是原文 70 条的逐条转述，本站不转载原文，所以没放。
- 计时器的输出就是 `review/70-ai-tips/meeting-<语言>.html`，原样。
