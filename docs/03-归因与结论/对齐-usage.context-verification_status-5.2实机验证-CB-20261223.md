# 对齐 · usage.context.verification_status §5.2 实机验证对齐（§286 / §288）

> 2026-12-23 · CODE · 依据：用户批准「同意跑第一批」C3。
> 对象：`docs/03-归因与结论/说明-usage.context-verification_status-语义边界-CB-20261221.md` §5.2（该文 2026-12-21 时点原文标「未做」；本件**不改原文**，只做增量对齐记录）。

## 一、§5.2 原判据（引原文）

原说明 §5.2（L47-57）：「实机验证（新件 5E8D15D1A72582D0；可执行判据，待用户批起服）——未做」，判据 5 条：

1. `verified` 分布可统计（按 A 公式复核），且与 5.1 逻辑一致；
2. `500 / invariant / restore guard` 全 0；
3. `deficit_now` 全 0（`[step-id]` 全量）；
4. `instrument_mismatch` / `retrieval_inactive` 全 0；
5. 池内请求 `verified == true`。

## 二、此后已发生的实机轮次（出处）

| 轮次 | 件 | 已观测数据 | 出处 |
|---|---|---|---|
| 12-22（§286） | 5E8D15D1A72582D0 | 同 DSH 会话 257 请求 verified 257/257、0 500/invariant | `docs/ninfer-kvmem-项目构建史.md` §286「阶段原因」 |
| 12-23（§288） | FACF1D19 | 130 请求全 done；0×500/invariant/fatal/error/recover；breaks 37,742 全 none；F_foreign 0/0；dump 274/274 块一致；`deficit_now` 37,742 拍 max=0 | §288「DSH 实机验证轮」段；`work/data/dsh_20261223_fixdsh5/recheck_current_analysis.txt` |

## 三、逐条对齐

| §5.2 判据 | §286（5E8D15D1） | §288（FACF1D19） | 对齐结论 |
|---|---|---|---|
| 1 verified 分布可统计 | 257/257 verified（有数据） | 引擎 stderr 日志不含 `usage.context.verification_status` → 未采集 | 部分有数据（§286）；§288 未采 |
| 2 500 / invariant / restore guard 全 0 | 0 500/invariant | 0×500/invariant/fatal/error/recover；breaks 37,742 全 none（restored_lt_total=0） | 有数据支持（限该次会话 n=1） |
| 3 deficit_now 全 0 | — | `[step-id]` 37,742 条 `deficit_now` 全部为 0（max=0，nonzero=0） | 有数据支持 |
| 4 instrument_mismatch / retrieval_inactive 全 0 | — | 日志无这两个 usage 字段（响应字段未入库） | 未对齐（未采集） |
| 5 池内请求 verified == true | — | 需 usage.context 样本；未采 | 未对齐（未采集） |

## 四、语义边界（不得外推）

- 130 请求全 done / 0×500 等 = 引擎侧计数 + 行为级：只证该次会话无故障与页序/边界不变量（F_foreign 0/0、dump 274/274、breaks 全 none）；**≠ KV 层无腐蚀**（承 §288 边界声明）。
- 三轮召回 6/6（40% 段 / 80% 段 / 压缩后 31–34% 段）：证据来源 = **TELE 转录（UIA）**，本仓无 transcript、未独立复核；属**行为级**证据（n=1、单场景、无旧件对照；摘要通道与 KV 通道不可分）→ **非 KV 层结论**（承 `work/data/CODE报告/20261223-v8.3对齐稿交叉审核回执_CODE.md` §4 与 `20261223-DSH实机复核_构建史_提交回执_CODE.md` §1.3）。
- `verified` 语义不变：`verified = (excess_restore_max == 0U) && !instrument_mismatch && !retrieval_inactive`，只答「restore 执行健康」，不宣称上下文完整（原说明 §二/§三）。

## 五、结论与未对齐项

- §5.2 的「未做」状态：**实机轮次已发生**（§286 5E8D15D1、§288 FACF1D19）；判据 2、3 有数据支持；判据 1 部分有数据（§286 257/257），§288 未采；判据 4、5 未采。
- 判定「§5.2 全部判据已实机验证」**不成立**（4/5 未采）→ 不写「实机验证通过」。
- 原说明文件正文未改（保留 2026-12-21 原文）；本件为增量对齐记录。
- 待补：FACF1D19 轮 `usage.context` 字段（verified / instrument_mismatch / retrieval_inactive）采集（下一轮起服/请求侧留档）。

## 六、引用

- `docs/03-归因与结论/说明-usage.context-verification_status-语义边界-CB-20261221.md`（§5.2 L47-57）
- `docs/ninfer-kvmem-项目构建史.md`（§286、§288）
- `work/data/dsh_20261223_fixdsh5/recheck_current_analysis.txt`
- `work/data/CODE报告/20261223-v8.3对齐稿交叉审核回执_CODE.md`
- `work/data/CODE报告/20261223-DSH实机复核_构建史_提交回执_CODE.md`（§1.3）
