# 预填充慢态判决·预登记 v3（2026-12-04 18:2x，待 TELE 审 / 用户批）

## 1. 机理边界（不预设同机制）

源码现状（已读）：
- select_retrieval_pages（context.cpp:1891）IDF/词面重叠选页，仅 restore 路径调用（:3207）
- restore_kv_pages_from_host（:1640）、demote_kv_pages_to_host（:2329）、install_resident_selection（:2690）
- 未找到名为"前缀校验/页命中扫描"的独立函数（本轮未执行该 grep，标未证）

写死两句：
1. 冷池（cached=0）停顿的"缓存定位"目前没有源码落点，只知发生在 prefill 状态建立阶段；
2. L2c（冷池形状）与 L2d（replay）分别判别，禁止跨档外推。

## 2. 假设 1 的循环解释

若成立，机理必须是"每批 demote 写到新的未触碰 host extent 页"：
prefill chunk(512 tok) -> 新建 ~8 页 -> 池满 -> demote ~8 页 -> 首次触碰缺页阻塞 -> 下一 chunk 重复（约 5s）
解释 5s 周期与"不累积"；但与"探针 P1 后也池满却不中招"矛盾 -> 标未解。若数据不支持，假设 1 降级。

## 3. 形状模板（L2a-d）

共用：model=swift-1.5-qwen3.8-27b-gsq-rco-iq3s、语料 evidence/corpus/20261204-prefill-natural.txt、temperature=0（L2c 起 0.7）。

| 档 | 差异 |
|---|---|
| L2a | stream=true + 单条 user（131,000 字符）+ max_tokens=8 |
| L2b | + tools 3 个最小 schema（get_time/read_file/http_get）+ 前置 2 条 assistant 历史（共 3 条） |
| L2c | + 消息扩到 120 条（**合成**：60 轮 user/assistant；user 每片 1,700 字符×60 = 102,000；assistant 每片 600 字符×60 = 36,000；合计 **138,000 字符**，cpt 1.757 ⇒ **≈78.5K tokens**，满足 ≥70K 门控） |
| L2d | 原样重发 L2c 的同一 messages 数组（同进程第二次请求） |

L2c 消息来源=合成，不裁剪 DSH 实录（避免夹带用户内容）。

## 4. L2d replay 触发判定

- cached_tokens/prompt_tokens >= 0.95 判 replay 命中
- 未达 0.95 记"未触发"，不参与判据
- 两次均未触发，直接上 L2f（307 消息 + tools 40 + 二次发送）

## 5. 停止规则

- 每档独立，阳性即停该档
- 任一档阳性即为"最小复现形状"，其余档不跑，直接 L2e
- 出现 ContextCacheExhausted / InvariantFailure / HTTP!=200，全批停并上报

## 6. GPU 与页故障采样（四条纪律）

1. 先起采样、后发请求，区间覆盖爆发与静默
2. nvidia-smi --query-gpu=utilization.gpu,memory.used,clocks.sm --format=csv -l 1
3. 静默窗 GPU 均值 <5% 判线程阻塞；>80% 判 kernel 空转；5-80% 判不可判，转 STEP_PROFILE/页故障
4. 并列 Memory: Page Faults/sec；采样缺失 >10% 的档记不可判

## 7. 判据与作废

- 复现：>=2 连续 5s 窗零 token 且 host 0.0%
- 未复现：3 条全部无连续双静默窗，且 prompt-cached >= 70,000
- 作废：HTTP!=200 / queue>1s / 可见性不足 / 采样缺失>10%
- 混合窗（有 token 但 host<10%）单列，不计静默

## 8. 前置

重起服清池（待用户授权）；起服后 4K 健康请求确认 [spec] 与 ring budgets 恒等式。

## 9. 押注

L2a 双方阴；L2b 我阳/你保留；L2c 双方阳；L2d 我阳/你中等偏高；L2f 双方阳。

## 10. 未证项

- "前缀校验/扫描"无源码落点
- 假设 1 与"探针池满不中招"的矛盾未解
- thinking medium 能否由请求体指定未验

## 11. 机理边界（R8 ① 的补齐版，替换 §1 的"未找到"表述）

**两条路径的入口函数已定位，停顿点未定位**：

| 场景 | 入口链（已读源码） | 关键判断 |
|---|---|---|
| 冷池 cached=0 | `ensure_sequence_kv_mapped`（context.cpp:3079）→ `ensure_mapped_to_tokens`（kv_store.h:1935）→ `install_resident_selection`（:2690） | `reuse_base==0` ⇒ **不走** rewrite-checkpoint 分支；plan-clamp 不触发 |
| replay cached=99.8% | 同链 + `request_plan.cpp:941-957` 的 `is_rewrite_checkpoint_restore(plan->reuse) && reuse_base % 64 != 0` → `plan-clamp`（裁到整页，记 `[diag] plan-clamp`） | 走 rewrite-checkpoint 分支，**会改 `plan->reuse_base` 与 `summary.reusable_prompt_tokens`** |

⇒ **"缓存定位"= `ensure_mapped_to_tokens` 与 reuse_base 计算这两步**；两者**不同路径**，故 **L2c 与 L2d 分别判别，禁止跨档外推**。
⇒ 但**停顿点仍未定位**（这两步都没有 5s 级等待的代码证据），§2 的"首次触碰缺页"仍只是候选。

**L2d 的 cache key**：源码未读到 replay 键的构造（`is_rewrite_checkpoint_restore` 只判 reuse 类别），**未验**；故 L2d 以 `cached/prompt ≥ 0.95` 作为"是否真触发 replay"的唯一判据，不依赖 key 语义。

## 12. 状态基线（引用）

- 起点：重起服后新池（现 pid 27704 池含 78.6K 语料页 + L0 130K 探针页，污染两轮）
- 慢态基准：req#59/96/207/253，TTFT 420.6/1055.9/643.4/669.4s，占空比 41.8–58%，爆发 153–461 tok/s，静默窗 host 0.0% 零 token 零日志
- 探针基准：38 窗 1 停顿（97% 占空比）
- replay 案：req#266 三连静默 15s，prefill 计算仅 262 tok
