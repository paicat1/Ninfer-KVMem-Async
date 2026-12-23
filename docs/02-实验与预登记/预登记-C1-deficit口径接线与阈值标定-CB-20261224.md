# 预登记 · C1 deficit 口径接线与阈值标定（diff_id / deficit_now）

> 预登记时间：2026-12-24，**先于实施**（本批只落本预登记文档，不实施任何 C1 接线代码；实施批次另获批并另出回执，不回改本件判据）。
> 依据：`work/data/TELE报告/20261223-下一步执行清单v8.3对齐稿_TELE.md` 表三 C1（deficit 口径接线预注册：日志 37,742 行、max 33）与 §六 未决 6（C1 阈值标定基准）。
> 数据基线：`logs/test_fixdsh5.log`（DSH 实机验证轮 fixdsh5，130 请求全 done）。

## 一、目的

把 `[step-id]` 逐拍诊断中的 deficit 口径（`diff_id` / `deficit_now`）接线为可落盘的聚合量，并预登记阈值标定方法，使后续实施有客观判据可依（不依赖主观判断）。

## 二、现网基线（logs/test_fixdsh5.log）

采集对象：日志内 `[step-id]` 行，形如：

```
[step-id] seq=4 site=mask which=text span=1 resident=1 hidden=0 hidden_state_max=0 planned=0 restored=0 budget=540 pool=1344 structural_now=0 deficit_now=0 expected=0 diff_id=0 usable_minus_resident=1343
```

统计脚本口径：逐行取 `diff_id=(\d+)` 与 `deficit_now=(\d+)`（单行一键值，整数 pages）。实测结果：

| 指标 | diff_id | deficit_now |
|---|---|---|
| 拍数（N） | 37,742 | 37,742 |
| max | 33 | 0 |
| min | 0 | 0 |
| p50 | 0 | 0 |
| p90 | 22 | 0 |
| p95 | 26 | 0 |
| p99 | 31 | 0 |
| p99.9 | 33 | 0 |
| mean | 6.7428 | 0 |
| 非零拍数 | 18,126 | 0 |
| 非零拍占比 | 48.03% | 0% |
| >33 拍数 / ==33 拍数 | 0 / 1 | 0 / 0 |

要点：
- 现网基线 `diff_id` 37,742 拍、max 33，与 v8.3 表三 C1 所列一致；
- `deficit_now` 同 37,742 拍全为 0（max 0、非零 0）；
- 分布特征：中位 0、上尾集中在 26–33（p95=26、p99=31、p99.9=33、max=33），约 48% 拍非零。

## 三、聚合字段设计（stats / reqlog 落盘量）

采集源：`[step-id]` 行中的 `diff_id`（主）与 `deficit_now`（辅，同口径）；每拍 1 个样本。建议按请求级（reqlog 每请求一行）与进程/窗口级（`ring_context_stats` 快照）各落一份，字段名可实施时对齐现有命名风格，语义如下（单位：pages / 计数）：

| 字段（建议名） | 含义 | 定义 |
|---|---|---|
| `diff_id_samples` | 拍数 | 该请求/窗口内 `[step-id]` 拍总数 N（含 0 值拍） |
| `diff_id_max` | 最大值 | `max(diff_id)`（N=0 时记 0） |
| `diff_id_p50` | 中位数 | 最近秩法（nearest-rank）：第 `ceil(0.50*N)` 个排序值 |
| `diff_id_p95` | 95 分位 | 最近秩法：第 `ceil(0.95*N)` 个排序值 |
| `diff_id_nonzero` | 非零拍数 | `count(diff_id > 0)`（与 `diff_id_samples` 成对，避免浮点） |
| `diff_id_nonzero_pct` | 非零拍占比 | `100.0 * diff_id_nonzero / diff_id_samples`（N=0 不输出/为 null） |
| `deficit_now_samples/max/p50/p95/nonzero/nonzero_pct` | 同口径辅量 | 对 `deficit_now` 按同定义计算（基线下全 0，用于回归监测） |

口径约定：
- 样本量 N=0：各字段记 0 且 `diff_id_samples=0`（或 null），不得把 0 拍样本当成正常样本；
- p50/p95 建议直接对原始 `diff_id` 拍值做最近秩（或 64-bit 直方图）；不使用平均分位插值；保留整数 pages；
- 窗口定义：实施时须明确「请求级」与「进程级累计/滚动窗口（如最近 256 拍）」两套作用域，字段分别落 reqlog 与 stats；
- 本批不实现接线；本件只登记字段设计与语义，不得改动 `verified` / `quality_grade` / `deficit_now` 的既有语义。

## 四、阈值标定方法

以 §二 现网基线为参考分布，标定「异常阈值」：

1. **基线样本要求（最小样本量）**：基线总拍数 N0 ≥ 10,000 才能用于 p99.9 级标定（尾部每侧支撑 ≥10 样本）；本次 N0=37,742 满足。
2. **判定窗口最小样本量**：单窗口/单请求 N_min = 100 拍；N < 100 只落样本量并标 `insufficient_sample`，不判异常。
3. **阈值定义（初始标定，来自当前基线）**：
   - `T_max = P99.9(baseline)`（本次 = 33 pages）：单拍 `diff_id > T_max` 记为越界拍；
   - `T_p95 = P95(baseline)`（本次 = 26 pages）：窗口 p95 超过则触发；
   - `T_nonzero(N) = p_nz + 3 * sqrt(p_nz * (1 - p_nz) / N)`，其中 `p_nz = 18,126 / 37,742 = 0.48026`（基线非零占比）；示例：N=100 时 ≈ 0.630，N=500 时 ≈ 0.547（按窗长计算）。
4. **判定规则（窗口级，N ≥ N_min）**：满足以下任一条件判「异常」，否则「正常」：
   - 越界拍数 `count(diff_id > T_max) ≥ 2`；或
   - 窗口 `p95(diff_id) > T_p95`；或
   - 窗口非零拍占比 `> T_nonzero(N)`。
   - 规则依据：单拍 > P99.9 的基线期望概率约 0.1%；N=100 窗口出现 ≥1 拍越界的纯偶然概率约 9.5%，要求 ≥2 拍越界可降至约 0.5% 量级；p95 与非零占比为辅助条件（3σ 控制）。
5. **阈值冻结与复算**：实施批次开工前须用同一口径脚本复算基线（记录 N0、max、p50/p95/p99/p99.9、非零占比、脚本原文）；若基线日志或采样口径发生变化，按本节 1–4 重算并在实施回执载明。本件只定义标定方法与初始阈值，不宣称已完成实机异常验证（v8.3 §六 未决 6 仍以「阈值标定基准」记录，待实施批用真实异常事件验证）。

## 五、预注册时间先于实施声明

- 本件落盘时间：2026-12-24；**先于 C1 任何接线实施、起服实验与字段落盘**。
- 本批（批次3 = C2 + C1 + A5）只新增本预登记文档；engine-src 内无任何 deficit/diff_id 接线改动（不新增 stats/reqlog 字段、不改采集路径）。
- 实施批次须另获批准并另出施工回执；判据与标定方法以本件为准，不回改。

## 六、引用

- `logs/test_fixdsh5.log`（`[step-id]` 行；`diff_id=` 37,742 拍、max 33；`deficit_now=` 37,742 拍全 0）
- `work/data/TELE报告/20261223-下一步执行清单v8.3对齐稿_TELE.md`（表三 C1、§六 未决 6）
- `work/data/CODE报告/20261224-批次3施工回执_CODE.md`（本批施工回执）
