# 说明 · usage.context.verification_status 语义与边界（定 A）

> 2026-12-21 · 用户裁决「定 A」；CODE 出 exact diff，TELE 审核通过（附三条要求，均已落实）。
> 21:2x 增补（用户同意）：§三.6（日志 `diff_id` ≠ `stats.identity_diff_max`，不可互证）与 §五 二分（逻辑重算 vs 实机重跑）。
> 21:3x 修订（TELE 复核）：§5.2 改为「新件跑一个新的真实长会话」判据——R3 未开 req-log、无请求体，不可复放。
> 适用：engine-main 之后含本次改动的版本（`openai_chat_response.cpp` verified 公式改动）。

## 一、现行公式（改后）

```
verified = (excess_restore_max == 0U) && !instrument_mismatch && !retrieval_inactive
```

- `excess_restore_max` = `rs.deficit_max_pages`（planned − restored 的历史最大；`generation_service.cpp:696` → `ring_context_stats.h:110-111 / 132-135`）。
- `instrument_mismatch` = `identity_diff_max > 2 || (geometry_missing && span != 0)`。
- `retrieval_inactive`（N7，**12-15 引入、非 12-14 原文**）= `hidden_max > 0 && (budget == 0 || planned == 0)`。

## 二、语义

**verified =「restore 执行健康」护栏**（12-14 O1 用户批原文语义）+ N7 检索失活守卫 + 恒等式自检。
**不宣称上下文完整。**

## 三、边界（禁止把 verified 读成「上下文完整」）

1. **B5_over 反例（12-14 实测）**：`restored == planned` 但 resident 少 28 页；若 `instrument_mismatch` 为假，A 下 `verified == true`——缺页不会必然被 verified 反映。（12-14 质检环 O1 原话：“excess_restore 只回答‘恢复机制有没有掉页’，不回答‘上下文是否完整’”。）
2. **超池请求** `hidden > 0`（structural = span − pool 必然；另有 ring 设计留槽 `kRingSlackPages = 8`，`context.cpp:3137`）时 `verified` 仍可为 true。完整/截断看 `quality_grade`（`full` / `truncated_by_capacity`）及 `hidden_max_pages` / `structural_hidden_pages` / `dropped_tokens`。
3. **超池 `[warning]` 文案** “Treat every answer to this request as unverified against its context” 是覆盖度警示，与 `verification_status` **非同义词**。
4. **`excess_hidden_max` 仅展示**（不参与 `verified`）：`span ≥ pool` 时 `excess_hidden ≡ pool − resident`（可用容量未驻留数）；`span < pool` 时该恒等式不成立；overpool 时 `excess_hidden ≥ 8`（ring slack）。
5. `identity_diff_max` 代数恒 0（P0 未修）→ `instrument_mismatch` 当前实际由 `geometry_missing` 腿支撑（已登记）。
6. **日志 `[step-id].diff_id` ≠ `stats.identity_diff_max`（同名不同义，不可互证）**：`context.cpp:2877-2882` 的日志 `diff_id` 用 `expected = structural + deficit`（planned−restored）口径（R3 最大 33）；`ring_context_stats.h:92-96` 的 stats `identity_diff_max` 用 `expected = structural + unfilled`（pool−resident）口径（恒 0）。拿日志 `diff_id` 去核 stats 结论会误得“269 mismatch”。

## 四、历史

- **12-14 O1（用户批）**：`verification_status` 语义 = “restore 执行健康”（`excess_restore_max == 0`），不宣称上下文完整；公式 `verified = (excess_restore_max == 0) && !instrument_mismatch`。
- **12-15 四方定稿**：改 hidden 轴 `verified = (excess_hidden_max <= 2) && !instrument_mismatch && !retrieval_inactive`；阈值 2 迁自 U6 instrument 阈值（`U6_offset=0 ⇒ threshold=2`，`20261214-U6-L2诊断回执_CODE.md` L40），从未针对 excess 标定。
- **12-21 发现**：`kRingSlackPages = 8`（`context.cpp:3135-3137` 设计留槽）使 `excess ≥ 8` 恒成立 ⇒ 12-15 判据对超池请求必经 unverified（R3 317 请求 269 unverified / 48 verified）；用户裁决「定 A」取回 12-14 语义，N7 保留并注明来源。

## 五、回归判据（预登记；逻辑重算 vs 实机验证 分列，不得混写）

**5.1 逻辑重算（只读旧日志；逻辑验证，非实机）**——已完成（2026-12-21 21:22 TELE 重算）：

- 输入：`logs\test_fixdsh4.log`（R3；实测 req# 1..317，started=done=317）；
- 结果：本仓复核 317/317 `verified`（`deficit > 0` 0；`inactive` 0；`mismatch` 0）。TELE 21:22 重算报 318/318（计数多 1 条口径差，不影响结论）；
- 同日志 `deficit_now` 全 0（56,647 拍基线）——否则 317/317 只是护栏没测到；
- 定性：**逻辑验证（新公式对旧事实的判定），不是实机验证**。

**5.2 实机验证（新件 5E8D15D1A72582D0；可执行判据，待用户批起服）**——未做：

- 前置事实：R3 那次 run 未开 req-log，**请求体（messages）没有留档**（`work\data` 最新 reqlog 为 12-19 08:48，无 12-18 R3 件）→ 同 317 请求**不可精确重放**；拿等 token 量假请求去跑，前缀/cache 全不一样，verified 分布不可比 → 不写“复放”。
- 判据（新件跑**一个新的真实长会话**，DSH 或 SWIFT 均可，先预登记）：
  1) `verified` 分布可统计（按 A 公式复核），且与 5.1 逻辑一致；
  2) `500 / invariant / restore guard` 全 0；
  3) `deficit_now` 全 0（`[step-id]` 全量）；
  4) `instrument_mismatch` / `retrieval_inactive` 全 0；
  5) 池内请求 `verified == true`。
- 若要将来能“复放同请求”：起服时开 `--request-log-jsonl` 留请求体，下次才谈复放。
- 未做前不得写“实机验证通过”。

辅助判据（不变）：

- B5_over 型（mismatch=true）→ unverified；
- N7 臂（budget=0 / hidden>0）→ unverified；
- 池内请求（span ≤ pool 且无异常）→ verified。
