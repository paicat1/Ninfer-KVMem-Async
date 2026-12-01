# Contract · S1（contracting 定稿 · 2026-11-30 用户批「均同意」）

## 战役范围

深池慢态 / 429 攻关（exploring v2 收敛版 Exploration.md 为依据）。

## 阶段与边界

| 阶段 | 内容 | 状态 |
|---|---|---|
| W1 | 429 判据定位（抛点/水位/计量粒度/数学表达） | ✅ 完成（20261130-W1_429判据定位.md，双向收敛） |
| W2 | 第一题 req#25→req#26 翻转（1.05s 时窗）+ 第二题 placement 判定链梳理 | 执行中（CODE，全只读） |
| W0 | 纯容量对照（--kv-capacity 1920→1856±N 页，斜率=每页换多少 token） | 待 W2 结果呈批 |
| DZ | 207K 复测（意义待 W1/W2 后重估：检索预算实验而非深池实验） | 待呈批，强依赖用户窗口 |
| 改码批 | EA（capture 打印）+CW（日志头 sha16）+DN（trunc refs/dev）——合并一次编译起服 | 待呈批 |
| 可观测性补丁 | 429 日志带 detail（区分四处抛点）——**独立于设计权衡，不触碰预算语义** | 待呈批 |

## 禁触

- `official-repo\`、`refs\`、upstream push（T-NO-FOREIGN-WRITE + push URL 物理禁用）
- 未批改码（exploring/contracting 阶段不动引擎源码；改码批须用户逐项批+T-BACKUP）
- 预算语义（share 60% / 压力分支 / wide 截断）——设计权衡调整属修复方向决策，须用户终裁后才动

## 语义不变项

- 门禁体系（PUBLISH-GATE/EOL/claim-repro/refs 等全链）
- 复现配方冻结（F6：飞艇港口会话+大重建反馈轮）
- telemetry 口径（full 日志、无 .gz）

## 验收义务

- 判据测前写死、一次一变量、真池复验、负结果入账
- 回执双通道五段（命令原文+输出原文+退出码 / [EVIDENCE] 落点 / 变更清单 / 风险与未了 / 下一步），禁定性词
- TELE 逐条独立复核 → 回传 CODE 交叉审核 → 收敛 → 呈用户终裁（2026-11-30 用户令）
