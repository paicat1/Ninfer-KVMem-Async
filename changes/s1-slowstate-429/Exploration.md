# Exploration · S1 深池慢态 / 429 攻关（exploring v2 双向收敛版 · 2026-11-30）

> 状态：exploring v2（CODE 挑刺 → TELE 复核收敛 → TELE 意见回审 → CODE 全盘接受+新假说 H-E → TELE 三项实证 → **收敛达成，无遗留分歧**；待用户终裁 contracting）。
> 收敛链留痕：CODE 挑刺 4 条（3 采纳 1 证伪撤回）→ TELE 两点补充（F2a 页粒度/W0 换轴需求）→ CODE 全接受 + **H-E 新假说**（证据块吃池）→ TELE 实证三条全成立 → 收敛。

## 一、战役衔接

- 防暴死子战役**结案**（500 家族三层修复实证：fix① rollback 钳制 / fix② Prefill 同步 / fix③ 规划期钳制；commit 1354531 已发布，详见构建史 §256-§258 + evidence/repro/fix3_baosi_three_layers_20261130.md）。
- 500 层清除后，**老深池问题（慢态 + 429 过载拒答）重新暴露为主要失败模式**——这是本战役最初的问题，从未声称修复。

## 二、已知事实（全部带证据）

| # | 事实 | 证据 |
|---|---|---|
| F1 | 429 = **admission 估算拒绝**（started 后 16-18ms，计划期即拒，非运行时碎片） | req#26 .104→.122（18ms）、req#27 .752→.768（16ms）逐毫秒实测 |
| F2 | **未解释观测**：fix①② 轮 191K 才 429，fix③ 轮 **req#27（137,135→137,088 钳制后）** 137K 即 429 | 两轮日志对比 |
| F2a | Q1 自因候选（CODE 提出+TELE 页粒度修正+CODE 认同可离线判定）：plan-clamp 下压 reuse_base → suffix 变长；**但本轮 drop=47<64 页粒度，suffix 5→52 同页——若 admission 按页计量则本轮不自因**；判定=从日志取 frontier/reuse_base 算 ceil/64 之差，W1 顺带出结果 | 钳制算术 + 双方收敛 |
| F2b | ring 水位零成本变量：`[ring] budgets: ...` 出现 23,998 次 | grep 实测 |
| **F9（H-E 假说 · 双方收敛核心）** | **证据块吃池**：req#27 失败前水位 `skeleton=80, evidence=1840, free=0 (pool 1920)`（L65085-65128）；evidence 预算=NINFER_KV_RETRIEVE 120000/64=**1875 页**，80+1875=**1955 > 1920 池容量=预算超订 35 页** → 池被检索证据块预订光，新 suffix 无页可分 → admission 429。**Q1 答案候选：不是"会话到多长"而是"检索证据块什么时候把池填满"；191K 轮只是当时 evidence 未满** | L65085-65128 vs L65281（429）；120000/64 算术；TELE 实证吻合 |
| F10 | 429 抛点不止一处："server overloaded" 源码无字面量（来自 RequestError(Overloaded) 包装），候选四处：engine_core.h:231（队列满）/:1686/:1943/:2212-2221（容量恢复路径），generation_service.cpp:71 统一成 429 | TELE 源码 grep 实证（字面量 0 命中+四处候选确认） |
| F3 | 双会话 KV 耗尽：`context cache exhausted: an idle Engine found no placement` | DSH 报错，已记情报 |
| F4 | 深池段 decode 两位数 tok/s（170K→191K 段）——老战役主目标未解 | 夜巡台账 v0-v84 |
| F5 | telemetry 基线 = logs\test_fix3_verify.log（65,281 行 full，fix③ 件 168541CA） | SERVE_TEE_LOG_MODE=full |
| F6 | 复现配方（冻结）：飞艇港口会话 + 大重建反馈轮 ×3-4 → 过池 → 顶 32K 上限 → turn-closure → plan-clamp | DSH 验证资产 |
| F7 | 残余风险（双方收敛定性）：**性能+过载耦合**——capture 组被丢→共享前缀发布变短→复用率降→prefill 增多→更早 429；未证正确性致命 | 台账第 58 轮 + CODE 反例链 |

## 三、问题分解（收敛版）

- **Q1（429 提前差异）**：主假说 **H-E 证据块吃池**（F9）——evidence 何时填满池；次候选 F2a 页粒度效应（W1 离线判定）。
- **Q2（429 准入判据）**：抛点逐点归属（F10 四处）+ **判据数学表达**（什么水位、什么计量触发）。
- **Q3（placement 耗尽机理）**：判定链跨 context_cache/materialization_planner.h 与 resource_manager.h 多层（成本中）。
- **Q4（深池慢态）**：衔接历史结论；**若 H-E 成立，F4 的"慢"可能与 evidence 填充的检索/实体化开销耦合——待 W1 数据**。

## 四、候选下一跳（收敛终版）

| 候选 | 内容 | 成本 | 需批 | 备注 |
|---|---|---|---|---|
| **W1** | 三条产出（CODE 定稿+TELE 实证）：①429 抛点逐点归属（F10 四处）②free/evidence 水位序列回溯（F2b 现成日志）③**evidence 预算 vs 池容量超订判定**（1955 vs 1920）+ admission 计量粒度（token vs page，F2a）+ 429 判据数学表达 | 低（全离线） | 否（只读） | **必先行**（约束 DZ） |
| W2 | Q3 placement 判定链梳理 | 中 | 否（只读） | |
| W0 | **换轴（CODE 建议+TELE 认同）**：纯容量对照——--kv-capacity 1920→1856（±N 页），只动可用页数不动复用语义；预期方向写死：容量↓则 429 提前，**斜率=每页换多少 token** | 中 | 是 | 原 shared-prefixes/NINFER_KV_RETRIEVE 轴混变量弃用 |
| DZ | 207K 复测——**意义待 W1 后重估**（若 H-E 成立则是"检索预算"实验而非"深池"实验） | 中高 | 是 | 强依赖用户窗口 |
| EA+CW+DN | capture 打印（TELE 证伪 CODE"或已有"，仍需改码）+ 日志头 sha16 + trunc refs/dev——**合并一次编译起服** | 低 | 是 | |

**优先序（收敛终版）**：W1 → W2 →（W1 结果定 H-E 真伪）→ W0 / DZ（按 W1 重估）→ EA+CW+DN 合并批。约束：W1 必须先行。

## 五、分工（终裁后生效）

- **TELE**：W1/W2 只读定位 + 判据预登记起草 + 每步独立复核；
- **CODE**：需批项实施 + 复现配方执行；
- **用户**：DP 令牌 + 发请求/起停/窗口裁决；
- **纪律**：判据测前写死、一次一变量、真池复验、配方冻结（F6）、负结果入账。

## 六、呈用户终裁

1. contracting 转入 + Contract.md 定稿（W1/W2 只读立即开跑；W0/DZ/改码批到点逐项请批）；
2. H-E 若 W1 证实：检索预算参数（NINFER_KV_RETRIEVE 120000 → 下调？）与池容量（1920）的配比修复进入战役目标——**这可能就是 429 的根治方向**；
3. DZ 窗口用户定。
