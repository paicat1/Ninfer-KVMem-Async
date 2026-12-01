# ChangeRecord · S1（深池慢态 / 429 攻关）

| batch | 时间 | 改了什么 | 为什么 | 怎么改 | 门控 |
|---|---|---|---|---|---|
| 0 | 2026-11-30 22:4x | 立项：Exploration.md（exploring） | 防暴死子战役结案（500 层清除实证），主线另一半（深池慢态/429）按用户令立项 | 纯静态文件，不动代码 | 无（exploring 阶段；contracting 需 Contract.md + DP 用户令牌） |
| 1 | 2026-11-30 22:5x | Exploration.md v1 收敛版 | CODE 挑刺 4 条（TELE 独立复核：3 实证采纳 + 1 证伪）——Q1 关键自因（plan-clamp→suffix 变长→更早 429）、F7 改判性能+过载耦合、W0 对照实验新增、四维表修正（W2 中/DZ 中高/EA 证伪后仍需改码/DN 并批）、优先序加 W1 先于 DZ 约束 | 纯静态文件 | 无（仍 exploring，待用户终裁 contracting） |
| 2 | 2026-11-30 23:0x | Exploration.md v2 双向收敛版 | TELE 意见回审 CODE → CODE 全盘接受（证伪撤回/页粒度认同/W0 换轴/优先序同意）+ 新假说 H-E 证据块吃池 → TELE 三项实证全成立（req#27 前水位 L65085-65128 evidence=1840/free=0；源码无 server overloaded 字面量；四处抛点确认）→ **收敛达成无遗留分歧**。新增：F9（H-E：80+1875=1955>1920 预算超订 35 页）、F10（抛点四处）、W0 换纯容量轴、W1 产出三条、DZ 意义待 W1 重估 | 纯静态文件 | 无（待用户终裁 contracting） |
| 3 | 2026-11-30 23:2x | W1 完成+复核+收敛；Contract.md 定稿；W2 开跑 | W1 报告（CODE）→ TELE 独立复核（4 条实证确认+1 处路径引用打回更正+复核深化发现 req#25/26 同 need=2143 结局翻转——「缺口页数」判据也有反例）→ 回传 CODE → CODE 接受勘误+两层定性+划归 W2/W0 → **W1 收敛**。用户三批「均同意」：W2 开跑（第一题 req#25→req#26 翻转 1.05s 时窗；第二题 placement 判定链）+ contracting 转入 + W0/DZ/改码批后置 | CODE 执行 W2（全只读）；TELE 监督+复核 | contracting（用户批） |
