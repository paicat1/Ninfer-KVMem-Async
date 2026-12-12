# 两条起服路径的对照（启动器 vs engine_ctl）

> 用户令（2026-11-29）：两路必须完全一致，严禁偏差；任何为测试而改的起服参数必须写明白。
> 本文件是"写明白"的落点，配合 `evidence\starts\start_contract.json`（契约）与 `start_ledger.jsonl`（台账）。

## 1. 两路怎么构造命令

| | 启动器 `ninfer_launcher.py` | `scripts\engine_ctl.ps1 -Action start` |
|---|---|---|
| CLI 来源 | `build_command()` L1408-1466 + 维度下拉 | 脚本内 `$cliArgs` 拼装 L451-472 |
| ENV 来源 | `KV_ENV`(L400-435) + `env_for_launch()`(L1676-1694) | 脚本内 `$env:` 默认值 L372-395 + `-Env` 覆盖 |
| 日志 | `logs\serve_<时间戳>.log` | `logs\test_<tag>.log` |
| 安装行为 | 直接起 `build-out` 件（不动在役件） | `-NoInstall` 直接起指定件；不带则该参数会走换装逻辑 |

## 2. 逐项对照（同档位：swift + 池 122,880 + 共享前缀 1）

### 2.1 CLI（22 项）

| 项 | 启动器 | engine_ctl | 一致 |
|---|---|---|---|
| `--host` | 127.0.0.1 | 127.0.0.1 | ✓ |
| `--port` | 8094 | 8094 | ✓ |
| `--model-id` | 由 `model_ids.json` 取 swift | 同（同一文件） | ✓ |
| `--max-context` | 262144 | 262144 | ✓ |
| `--kv-capacity` | 122880（档位决定） | 122880（`-Pool`） | ✓ |
| `--cuda-graph-allowance-mib` | 64 | 64 | ✓ |
| `--wddm-budget-arithmetic-only` | 有 | 有 | ✓ |
| `--kv-dtype` | rk8v4 | rk8v4 | ✓ |
| `--max-private-continuations` | 1 | 1 | ✓ |
| `--host-kv-mib` | 16384 | 16384 | ✓ |
| `--prefill-chunk` | 512 | 512 | ✓ |
| `--spec` | mtp | mtp | ✓ |
| `--draft-tokens` | 3 | 3 | ✓ |
| `--vision` + `--vision-residency overlay` | 有 | 有 | ✓ |
| `--default-max-tokens` | 32768 | 32768 | ✓ |
| `--default-reasoning-effort` | high | high | ✓ |
| `--default-thinking-budget` | 16000 | 16000 | ✓ |
| `--max-concurrency` | 1 | 1 | ✓ |
| `--max-shared-prefixes` | 0 后追加 1 | 0 后追加 1 | ✓ |
| `--presence-penalty` / `--temperature` / `--top-p` / `--top-k` | 0 / 0.7 / 0.9 / 20 | 同 | ✓ |
| `--recover-invariant-failures` | 有 | 有 | ✓ |

### 2.2 ENV（15 项）

| 变量 | 启动器 | engine_ctl | 一致 |
|---|---|---|---|
| `NINFER_KV_WINDOW` | 122880（维度覆盖） | 122880（默认 32768，起服时用 `-Env` 覆盖） | ✓ |
| `NINFER_KV_SINK` | 5120 | 5120 | ✓ |
| `NINFER_KV_RETRIEVE` | 120000 | 120000（默认 8192，用 `-Env` 覆盖） | ✓ |
| `NINFER_KV_RETRIEVE_SHARE` | 60 | 60（2026-11-29 补） | ✓ |
| `NINFER_TERNARY_KVMEM_SCORE_BUDGET` | 131072 | 131072（2026-11-29 补） | ✓ |
| `NINFER_TERNARY_KVMEM_SCORE` | 1 | 1（2026-11-29 补） | ✓ |
| `NINFER_KV_RING` | 1 | 1 | ✓ |
| `NINFER_HOST_PAGEABLE` | 1 | 1 | ✓ |
| `NINFER_KV_REUSE_HOSTBACKED` | 1 | 1 | ✓ |
| `NINFER_C7_LAZY_SCORE` | 1 | 1（2026-11-29 补） | ✓ |
| `NINFER_C7_LAZY_POOL_BLOCKS` | 池/64 = 1920 | 池/64 = 1920（2026-11-29 补） | ✓ |
| `NINFER_ASYNC_DEMOTE` | 1（异步开档） | 1（engine_ctl L405 显式默认） | ✓ |
| `NINFER_ASYNC_DEMOTE_DEPTH` | 2 | 2（`-Depth`） | ✓ |
| `NINFER_DEMOTE_PROFILE` | 未设 | 空串（2026-11-29 改；引擎判 `env[0]=='1'`，两者等价） | ✓ |
| `SERVE_TEE_LOG_MODE` | 由"日志"下拉 | 由 `-Env` 传（判据轮必须 full） | ✓ |

## 3. 已知的非参数差异（不影响引擎行为，但必须知道）

1. **日志文件名不同**：`serve_<时间戳>.log` vs `test_<tag>.log`。对账时要按内容比，不要按文件名比。
2. **`-NoInstall`**：engine_ctl 用它直接从指定件起、不动在役件；启动器本来就指向 `build-out` 件，同样不动在役件。两者都不改部署状态。
3. **tee 头部 env 清单**：2026-11-29 之前只打印 10 个键，C7/TERNARY/REUSE 三个看不见——这正是"两路无法举证一致"的根源。已改成 15 个键，**下次起服生效**。

## 4. 如何当场举证两路一致

- engine_ctl 侧（不起服，只导出）：
  `scripts\engine_ctl.ps1 -Action start -GuardOnly -Dump ...` → 打印 `DUMP-ENV` / `DUMP-CLI`。
- 启动器侧：起服后看日志头 `CMD:` 与 15 行 `ENV:`。
- 两边逐项 diff；`start_guard.ps1` 也会把本次与上一次起服（无论来自哪条路）的差异打出来，并落 `start_ledger.jsonl`。

## 5. 为测试改参数时的义务（用户令）

1. 先在 `start_contract.json` 之外明确写出"改哪一项、原值、新值、为什么"；
2. 起服必须带 `-DiffReason "..."`，否则 `start_guard` 拒绝起服；
3. 起服后把差异表原文贴给用户，不等用户问；
4. 测试结束必须说明"是否已恢复契约值"，恢复也要落一条台账。

> **2026-12-01 主力目录切换（用户批准）**：在役件路径改为 `build-out\build-1208b\apps\ninfer-serve.exe`。
> 原因：旧目录 `build-1208a` 内的 DLL 被在役引擎锁定，`header_guard` 清目录失败（exit 10）。
> 旧目录与 `.run*` 历史映像在停服后统一清理。契约 JSON 的 `exe` 字段同步指向新目录。
