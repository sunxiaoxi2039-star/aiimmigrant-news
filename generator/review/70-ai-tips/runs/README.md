# 试跑存档 / Testläufe / Test runs

页面上的结果都从这里取，不手抄。2026-12-24 用 Claude 命令行版跑，系统提示词只有一句 "You are a helpful assistant."，不带别的上下文，也不带工具；只有 `skill.*` 那几次，允许它打开装好的 Skill。

**DE:** Alle Ergebnisse auf der Seite stammen unverändert aus diesen Dateien, der Kostenzähler liegt in `review/70-ai-tips/meeting-<Sprache>.html`. Getestet am 24.12.2026 mit Claude in der Kommandozeile, ohne weiteren Kontext und ohne Werkzeuge; nur bei `skill.*` durfte die KI den installierten Skill öffnen. Die Zahl im Dateinamen ist der Durchlauf, außer bei `wf.*`: Dort ist sie der Schritt des Workflows, und jeder Schritt lief einmal. `a` und `b` sind zwei kleinere Claude-Modelle, `.in.txt` ist das, was wir geschrieben haben. Die übrigen Eingaben liegen in `../copy/`; vor Schritt 2 und 4 schrieben wir nur „Weiter.“ und „Passt so. Mach die Karte.“

**EN:** Every result on the page comes from these files, unchanged; the meeting tool is in `review/70-ai-tips/meeting-<language>.html`. Tested on 24 December 2026 with Claude on the command line, without any other context and without tools; only in the `skill.*` runs could the AI open the installed skill. The number in a file name is the run, except for `wf.*`: there it is the step of the workflow, and each step ran once. `a` and `b` are two smaller Claude models, `.in.txt` is what we wrote. All other inputs are in `../copy/`; before steps 2 and 4 we only replied “Next.” and “Looks good. Make the card.”

- `mail-short.*`、`mail.*`：一句话版、四行版，各语言各 3 次。页面放第 1 次。
- `mail-short.<语言>.a / .b`、`mail.<语言>.a / .b`：同样两段话，各发给另外两个更小的 Claude 型号一次，只为看换个型号结论还在不在。空格只数邮件本身：一句话版中文 16、15，德文 16、14，英文 10、9；四行版 6 次都是 0。
- `mail-in-german.zh.*`：中文提示词的「要」那行加一句「用德语写」，试了 2 次，都回一封德文信，0 个空。
- `blank-notice.*`、`blank-reply.*`：空白版各填两样东西（放假通知、回客人的话），各 1 次，都是 0 个空。页面放的是放假通知。
- `skill.*`：把 `../copy/skill.<语言>.md` 真装成 Skill，再说 `../copy/sofa.<语言>.txt` 那句话，它自己触发。
- `skill-paste.*`：不装，把同一份 Skill 和同一句话一起贴进一个新对话。三种语言都照着做了：先列任务单，再写广告，最后核对。
- `wf.<语言>.2–4`：工作流第 2 到 4 步。`wf.<语言>.3.in.txt` 是我们在第 3 步给的原话；第 2 步之前只回了「继续」，第 4 步之前只回了「可以，做成卡片。」。第 1 步的输出是原文 70 条的逐条转述，本站不转载原文，所以没放。
- 计时器的输出就是 `review/70-ai-tips/meeting-<语言>.html`，原样。
