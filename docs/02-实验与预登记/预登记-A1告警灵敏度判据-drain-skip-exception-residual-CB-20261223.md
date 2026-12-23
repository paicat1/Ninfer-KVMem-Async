# 预登记 · A1 告警灵敏度判据（drain-skip / drain-exception / drain-residual）

> 预登记时间：2026-12-23，**先于实验**（本件落盘时注入实现与注入起服均未执行；实验后另出回执，不回改本件判据）。
> 代码基线：engine-src `line-coder390` @ `9ba408c` + 第二批 A2 工作树改动；下列行号以该工作树为准。
> 对象：第一批 A1 观测（`g_drain_exception_count` / `[ninfer] drain-exception` / `[ninfer] drain-residual`）与第二批 A2 观测（`g_drain_skip_count` / `[ninfer] drain-skip`）。

## 一、目的

1. 对 A1/A2 三条观测（`drain-exception` / `drain-residual` / `drain-skip`）做故障注入灵敏度判据：注入后告警可见即信号链灵敏。
2. 未注入时三条观测全 0（零基线、无误报）。

## 二、注入点与开关语义

开关：环境变量 `NINFER_FAULT_DRAIN`

- 解析语义：未设置或 `0`（或除 `1`/`2` 以外的值）= 关闭，零行为影响；`1` = 一次性异常注入；`2` = 一次性跳过 publish 注入。与 `demote_profile_enabled()`（context.cpp 匿名命名空间）同形，进程内静态读取一次。
- 一次性：进程内 `std::atomic<bool>` once 标志（`exchange(true)`），只有首个满足条件的调用触发注入，之后不再触发（单进程最多 1 次）。

### 2.1 `NINFER_FAULT_DRAIN=1`（异常注入，制造 live 残留）

- 注入位置：`ProgramImpl::retire_pending_demote`（context.cpp L2366 起）首部，
  - 锚点：`if (!slot.reservation) { return; }`（L2367）之后、`const double t_wait0 = ...`（L2368）之前；
  - 动作：当开关为 `1` 且 once 标志首次置位时 `throw std::runtime_error("NINFER_FAULT_DRAIN=1")`。
- 信号链推导（引当前代码）：
  1. 异常沿 `retire_pending_demote` 上抛至 `drain_pending_demotes` 的 `drain` lambda `catch (...)`（context.cpp L2418）；
  2. `++g_drain_exception_count`（L2419）并打印 `[ninfer] drain-exception: count=%llu text_live=%u backend_live=%u`（L2420-2424）；
  3. 抛出点在 `retire(*slot)` 内，`drain_pending_ring_loop` 的 `ring->claimed_pages -= claimed; ring->pop();`（program_impl.h L592-593）被跳过 ⇒ 该环 `live` 保持 >0；
  4. 两次 `drain(...)` 结束后 `text_live_after > 0` 或 `backend_live_after > 0` ⇒ 打印 `[ninfer] drain-residual: text_live=%u backend_live=%u`（context.cpp L2429-2436）。
- 请求层：`drain_pending_demotes` 为 `noexcept` 且 `catch (...)` 吞掉该异常，不向 finish/abort 外层传播；期望 HTTP 200（若出现 500 记入回执异常观察项，不改判据）。one-shot 用完后后续 drain 可正常退休残留 slot。
- 触发前提：必须有 `retire_pending_demote` 被调用且 `slot.reservation` 非空（异步 demote 退休路径；需上下文压力/超池等场景产生 live slot）。整轮无 demote ⇒ 注入点未到达，记「未触达」，不得记「信号不灵敏」。

### 2.2 `NINFER_FAULT_DRAIN=2`（跳过 publish，对照不制造 live 残留）

- 注入位置：同函数 publish 分支条件（context.cpp L2371-2372 起）：
  `if (slot.submitted && host_kv_extents != nullptr && !host_kv_extents->publish(std::move(*slot.reservation))) {`
- 动作：开关为 `2` 且 once 标志首次置位时，不调用 `host_kv_extents->publish(...)`，直接走既有 declined-publish 分支（L2373-2378：`slot.reservation.reset(); slot.handles.clear(); slot.submitted = false; return;`，保留 device replica 契约）。
- 机制说明：`retire_pending_demote` 正常返回 ⇒ `drain_pending_ring_loop` 仍执行 `claimed_pages -= claimed; pop()`（program_impl.h L592-593）⇒ `live` 归 0；**该注入不产生 drain-residual，也不产生 drain-exception**。用于对照验证「publish 未发生但正常出队」不被误报为残留。
- 若实验目标是「制造 live 残留」，只用 `NINFER_FAULT_DRAIN=1`（异常路径）；`=2` 仅作不误报对照。

### 2.3 A2 observe helper（被观测对象）

- `ProgramImpl::note_drain_skip(const char* site, const char* reason)`（声明 program_impl.h L1219；定义 context.cpp L2396-2407）：读 `pending_demote_text_`/`pending_demote_backend_` 的 `live`，任一 >0 时 `++g_drain_skip_count`（context.cpp L2180）并打印 `[ninfer] drain-skip: site=%s reason=%s text_live=%u backend_live=%u`（L2403-2405）。
- 4 个调用点（commit.cpp）：`finish` guard（L612，`site=finish reason=guard`）、`finish` lifecycle（L620，`site=finish reason=lifecycle`）、`abort` guard（L801，`site=abort reason=guard`）、`abort` lifecycle（L807，`site=abort reason=lifecycle`）——均为 drain 之前的早退分支。

## 三、期望信号表

| 场景 | 开关 `NINFER_FAULT_DRAIN` | 注入点触达条件 | drain-exception（计数/行） | drain-residual | drain-skip | 请求结果（期望） |
|---|---|---|---|---|---|---|
| 对照（无注入） | 未设或 `0` | — | 0 / 无 | 无 | 0（无天然命中时） | 200 / done |
| 注入-异常 | `1` | 进程首个 `retire_pending_demote` 且 `slot.reservation` 非空 | ≥1（首现 `count=1`） | 出现（`text_live>0` 或 `backend_live>0`） | 视场景（通常 0；若之后某次 finish/abort 命中 4 条早退分支且环仍 live>0 则出现） | 200（异常被 `catch (...)` 吞掉，不期望 500） |
| 注入-跳过 publish | `2` | 进程首个进入 publish 分支的 `retire_pending_demote` | 0 / 无 | 无（`live` 正常归零） | 0（期望） | 200（declined 分支不抛） |

日志行格式（判读用，逐字匹配）：

- `[ninfer] drain-exception: count=%llu text_live=%u backend_live=%u`
- `[ninfer] drain-residual: text_live=%u backend_live=%u`
- `[ninfer] drain-skip: site=%s reason=%s text_live=%u backend_live=%u`

辅助计数（确认注入点是否被触达）：`NINFER_DEMOTE_PROFILE=1` 时 `[ninfer] ensure profile: ...` 行数、`[ninfer] demote profile: ...` 行数。

## 四、通过标准

1. **灵敏度（注入后告警可见即信号链灵敏）**：设 `NINFER_FAULT_DRAIN=1` 且注入点被触达（至少一次 `retire_pending_demote` with `slot.reservation`）⇒ stderr 日志出现 `[ninfer] drain-exception: count=…`（count ≥ 1）且出现 `[ninfer] drain-residual:` 行 ⇒ 判「信号链灵敏」。若同时跑 `=2` 对照 ⇒ 期望 drain-exception=0、drain-residual=0（不误报）。
2. **零基线（未注入时三项全 0）**：不设 `NINFER_FAULT_DRAIN`（或 `=0`）的对照轮 ⇒ drain-exception 计数=0、drain-residual=0、drain-skip=0（三项全 0）⇒ 判「零基线成立」。
3. **总判定**：1 与 2 同时成立 = 通过；任一项不符 = 未通过，回执贴日志原文与计数，不改本判据。
4. 数据来源：引擎 stderr 日志（`logs/test_<tag>.log`）逐行计数 + 请求状态（req done/HTTP）；日志级别需保留 `[ninfer]` 行（`SERVE_TEE_LOG_MODE` 非采样或确认关键行全留）。

## 五、前提与边界

- 本件只做预登记，不含注入源码改动；注入实现另批，实现时按 §二 锚点定位（行号以 A2 工作树为准，实现前先 grep 锚点确认）。
- 若整轮无 demote（无 live slot），`=1`/`=2` 均不触达 ⇒ 记「未触达」，需改在压力/超池场景重跑，不得以「未触发」判「不灵敏」。
- 对照轮若天然出现 drain-skip（真实并发下 finish/abort 早退且环 live>0），如实记录其 `site/reason/live` 原文并单列；零基线判据针对「未注入轮三项全 0」，出现天然命中时以实际日志为准并在回执说明。
- 实验执行涉及起服/参数/环境变量，另按起服契约与授权流程办理，不在本件范围。
