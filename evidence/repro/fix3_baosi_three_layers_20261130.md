# 复现记录：长会话 500 三层（2026-11-30）

## 条件

- 件：`ninfer-serve.exe` sha16 `AC09D862`（fix①）→ `2D441CB3`（fix②）→ `168541CA`（fix③）。
- 起服：`engine_ctl.ps1`，契约参数（`--kv-capacity 122880`、`--max-context 262144`、`--max-shared-prefixes 1`、depth 2、`SERVE_TEE_LOG_MODE=full`）。
- 会话形态：DSH 长会话，单轮输出顶满 32,768 后紧接下一轮（检查点路径）；prompt 151K–207K。
- 判据：日志明文（无 `.gz`），grep `[diag] plan-clamp` / `[diag] rewrite-restore` / `HTTP 500` / `exceeded the admitted prompt suffix`。

## 运行记录

| # | 件 | 场景 | 观测 | 结果 |
|---|---|---|---|---|
| A1 | AC09D862（fix①） | 分支回退，committed 174,841 → frontier 142,016 | `[diag] rollback: 142069 -> 142016`；trunc ×2 pass=1；随后 `resident rewrite checkpoint has no complete KV allocation`（`text_kv_valid=207488 base=207527`） | HTTP 500 |
| A2 | 2D441CB3（fix②） | 同一形态，req#62 | `[diag] rewrite-restore: text_kv_valid=201152 base=201152 backend_valid=201151`；随后 `prefill unit exceeded the admitted prompt suffix`（admitted 616 vs 实际 626） | HTTP 500 |
| B1 | 168541CA（fix③） | 同一形态，两次检查点恢复 | `[diag] plan-clamp: path=3 118545→118528`；`rewrite-restore: 46341==46341` | 存活 |
| B2 | 168541CA（fix③） | 深池再一轮 | `[diag] plan-clamp: 137135→137088`；`rewrite-restore: 110333==110333`；`HTTP 500`=0、`exceeded`=0 | 存活（137K 处出现 `HTTP 429 server overloaded`） |

数据来源：`logs\test_fix1_verify.log`、`logs\test_fix2_verify.log`、`logs\test_fix3_verify.log`（65,281 行）。
