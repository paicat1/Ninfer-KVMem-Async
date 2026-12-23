# B5 · prefill-chunk 扫描结论（512 基线 vs 640/768/1024 边界探针）

> 2026-12-24 · CODE · 依据：`work/data/TELE报告/20261223-下一步执行清单v8.3对齐稿_TELE.md` 表二 B5（prefill chunk 512→1024/2048，%128==0）与用户令「v8.3 要做的事全部做完」（夜巡模式）。
> 固定条件：exe=`build-out/build-1208a/apps/ninfer-serve.exe`（sha256 `906C14192D6006437457DC1AB1BE249880715479BD8EC389CEBE05FEEB92EDB1`，691,298,304 B，批次3 构建产物）；env/argv/flags 与 `evidence/starts/start_ledger.jsonl` L312（fixdsh5 基线）快照一致（16 键 env / 22 CLI / 3 flags），唯一新增 env `NINFER_DEMOTE_PROFILE=1`；`--kv-capacity 86016`（86,016 tokens）、`--host-kv-mib 16384`、权重 12.3 GiB；单卡 RTX 5080 16 GB（16303 MiB）。

## 一、设计

- **A 组（512 基线）**：`--prefill-chunk 512`（基线值）。起服记录 `start_ledger` L314（tag `batch3_b5_512`），日志 `logs/test_batch3_b5_512.log`。
- **边界探针（640 / 768 / 1024）**：其余参数/env 与 A 组全同，唯一差异 `--prefill-chunk` 依次取 640、768、1024（均为 128 的倍数）。对应起服记录 `start_ledger` L317（640）/ L316（768）/ L315（1024），日志 `logs/test_batch3_b5_640.log` / `logs/test_batch3_b5_768.log` / `logs/test_batch3_b5_1024.log`。
- 目的：以单变量扫描 512 与「更大 chunk」在本机的可行域分界。

## 二、A 组实测（chunk=512）

| 请求 | prompt tokens | TTFT | total | prefill | decode | 日志行 |
|---|---:|---:|---:|---:|---:|---|
| req#1 | 63,554 | 3m 8.6s | 3m 9.4s | 337.0 tok/s | 28.8 tok/s | `logs/test_batch3_b5_512.log` L1283 |
| req#2 | 91,770 | 5m 35.0s | 5m 36.0s | 274.0 tok/s | 29.1 tok/s | `logs/test_batch3_b5_512.log` L3460 |

- 两条请求 cache 均 0 (0.0%)；req#1 output 23 / req#2 output 30；mtp accepted 13/30 (43.3%) / 18/39 (46.2%)。
- 上下文统计（响应 usage.context 观测）：
  - span 994→1435 页（req#1→req#2）；
  - req#2 超池（span 1435 > pool 1344）：`quality_grade=truncated_by_capacity`、`structural_hidden_pages=91`（=1435−1344）、`excess_hidden_max_pages=21`、`verification_status=verified`、`span_unfilled_pages=0`；
  - req#1 span 994（≤pool 1344）时 `span_unfilled_pages=0`（resident 与 span 相等）：`span_unfilled_pages = (span_pages <= pool_usable && resident_pages < span_pages) ? (span_pages - resident_pages) : 0`。
- `verified` 为执行健康判据（restore 无亏空 && 恒等式自检未破 && 检索未失活），不宣称上下文完整；完整/截断看 `quality_grade`。

## 三、边界探针失败实测（640 / 768 / 1024 全部 FAILED）

| chunk | start_ledger | 日志 | 起服结果 | required (B) | available (B) | 差额 (B) |
|---:|---|---|---|---:|---:|---:|
| 1024 | L315 | `logs/test_batch3_b5_1024.log` | FAILED（waitready exit 2） | 3,728,732,416 | 3,268,097,024 | 460,635,392（≈439.3 MiB） |
| 768 | L316 | `logs/test_batch3_b5_768.log` | FAILED（waitready exit 2） | 3,728,732,416 | 3,268,097,024 | 460,635,392（≈439.3 MiB） |
| 640 | L317 | `logs/test_batch3_b5_640.log` | FAILED（waitready exit 2） | 3,728,732,416 | 3,268,097,024 | 460,635,392（≈439.3 MiB） |

- 三次失败日志原文一致（各日志 L29-31）：
  - `ERROR startup failed | finalizing target | <xxx> ms`
  - `ERROR engine init | FAILED while constructing the service: requested Engine runtime reservation requires 3728732416 bytes, but only 3268097024 bytes are available for runtime capacity`
  - `FATAL server failed during startup | requested Engine runtime reservation requires 3728732416 bytes, but only 3268097024 bytes are available for runtime capacity`
- 三次均 `serve_tee end (exit=1)`，未达 `listening on`，`/v1/models` 无监听。
- **三者 required/available 数字逐字节相同（3,728,732,416 / 3,268,097,024），降低 chunk 未降低该预留；仅 512 可起（A 组 L314）。**

## 四、观测副产物

- **A5（retire 尾延迟）**：A 组日志首样本 `[ninfer] retire latency: samples=1 p50=0.10ms p95=0.10ms`（`NINFER_DEMOTE_PROFILE=1` 下触发；固定桶上界 0.01/0.1/1/10/100 ms）。
- **demote profile**：A 组日志 `[ninfer] demote profile` 共 52 行；其中 `retire wait=0.00ms publish+drop=0.01ms` 共 20 行，其余 32 行为 batch submit / 批次结算明细。
- **A2（drain-skip / drain-exception / drain-residual）**：A 组日志三者均 0 行（`grep -c` 各 0）。
- 注：A5/A2 为观测字段，不改执行路径；边界探针失败发生于启动阶段，未产生请求/观测样本。

## 五、结论

- 本机（16 GB 卡 + 12.3 GiB 权重 + `--host-kv-mib 16384` + `--kv-capacity 86016`）下：`--prefill-chunk 512` 可起服并完成 req#1/req#2；`640/768/1024` 均因 `Engine runtime reservation 3,728,732,416 B > 可用 3,268,097,024 B`（缺 460,635,392 B ≈ 439.3 MiB）无法起服。
- **chunk > 512 不可行，维持 512**。复测前提：更大显存，或降低 `--host-kv-mib`（/其它容量占用）后才可复测。

## 六、边界

- 单卡（RTX 5080 16 GB）、单次起服、n 小（A 组 2 条请求；边界探针仅启动探针、无请求数据）。
- **不构成「chunk 调大无收益」的普遍结论**：640/768/1024 未进入请求处理阶段，未测吞吐/延迟；本结论只证明本机当前硬件+参数配置下的可行域（>512 不可起服）。
- `demote profile` 52 次为日志行数口径（含非 retire 的 batch 明细 32 行）；retire 明细 20 行取值均为 `wait=0.00ms publish+drop=0.01ms`。

## 七、引用

- `logs/test_batch3_b5_512.log`（L1283 req#1 done、L3460 req#2 done；`retire latency: samples=1` 行；`demote profile` 52 行）
- `logs/test_batch3_b5_1024.log`、`logs/test_batch3_b5_768.log`、`logs/test_batch3_b5_640.log`（各 L29-31 FATAL）
- `evidence/starts/start_ledger.jsonl` L314（A 512）/ L315（1024）/ L316（768）/ L317（640）
- 回执：`work/data/CODE报告/20261224-B5-groupA起服回执_CODE.md`、`20261224-B5组切换回执_CODE.md`、`20261224-B5-groupB2起服回执_CODE.md`、`20261224-B5-groupB3chunk640回执_CODE.md`
- `work/data/TELE报告/20261223-下一步执行清单v8.3对齐稿_TELE.md`（表二 B5）
