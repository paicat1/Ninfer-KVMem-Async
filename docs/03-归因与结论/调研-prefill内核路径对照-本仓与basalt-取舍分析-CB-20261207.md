# 调研 · prefill 内核路径对照：本仓 vs Basalt（v2 · H1 翻案版）

> 2026-12-07 · 办公室侧（只读调研 + 算术分解，不施工、不写构建史）
> **v2 变更（重要）**：**H1 被本仓源码翻案**——「IQ3_S 走 SIMT、吃不到 tensor core」是**错的**。本仓有 `ggml_mmq_iq3_s.cu` 专用 integer tensor-core 内核，且 `IQ3_S` 在分派表内。连锁：**B 路（换格式解锁 tensor core）动机崩塌**，结论自动落到「A 路优先」。
> 基线：本仓 `origin/engine-main = ce3e231`；对照仓 `refs/basalt = 6137925`（12-07）
> 证据分级：**①源码实锤**｜**②实测数**｜**③推算**｜**④推断待验**

---

## 〇、五句结论

1. **我们已有 integer tensor-core 内核，且 `IQ3_S` 在分派表内**（源码实锤）；**但「运行时一定落 mma」仍未经实测**（mmq 有 dp4a 退化分支）——「吃不到 tensor core」的血统推断不成立，反之亦不可断言。
2. **所以差距不是「有没有内核」**，而是 **MMQ 的 tile/利用率** + **我们独有的架构税**（逐 chunk 打分与搬页，约 1.5×）。
3. **按 per-token 墙钟折算，效率差约 2.4×**（不再用混合分母的「40 TFLOPS」）：本仓 **2.05 ms/token**（扣税后 1.07），Basalt **0.23 ms/token**；扣税比 4.65× ÷ 硬件 1.9× ≈ **2.4×**。
4. **B 路出局、C 路更不值**：B 假设的「换 K-quant 解锁 tensor core」不成立；且池缩到 ~110K 会让 **120K 交付口径直接变成超池格**——不是口径重标，是**交付面塌方**。
5. **真正该做的四条零改码测量**：ncu tensor pipe 利用率、nsys GEMM/打分占比（同会话）、链路带宽（bitwise 上限）、同机同态 120K 基线。

---

## 一、H1 翻案：源码三链（本报告最重要的一节）

| # | 证据 | 内容 |
|---|---|---|
| ① | `src/ops/linear/gguf/ggml_mmq_iq3_s.cu`（6 行） | 注释：「**The integer tensor-core product for one block type**, in its own unit so the heavy template builds in parallel with the others」+ `NINFER_GGUF_MATRIX_INSTANCE(GGML_TYPE_IQ3_S);` |
| ② | `ggml_bridge.cu` L422-439（`matrix_product`） | 分派表：`Q8_0/Q2_K…Q6_K/IQ2_*/IQ3_XXS/**IQ3_S**/IQ1_S/IQ4_NL/IQ4_XS`；**`IQ1_M` 是唯一 `break`**（无整数内核） |
| ③ | `ggml_bridge.cu` L404（`matrix_fixup_bytes`） | `IQ3_S` 在列 ⇒ MMQ 工作区完整支持 |
| ④ | `ggml_bridge_mmq.cuh` 头注 | 「Host side of ggml's integer tensor-core matrix kernel（mmq.cuh launch_mul_mat_q）」 |

**⇒ v1 的「血统推断」作废**：那是按旧版 llama.cpp 的知识推的，没有读本仓 vendored 代码。**错误性质与「日志反压」「SCORE_BUDGET」同族：拿未验证的前提往下推。**

**ncu 仍然要做，但问题变了**：

```
不是「是否走 tensor core」（源码已答：走）
而是「运行时确认落在 mmq 分支 + mma 利用率多少」
```

之所以还要确认：`mmq` 有 dp4a 退化分支，且 tile 效率取决于形状/配置。

---

## 二、第二处更正：Basalt 的 27B 不是 Q6_K/Q8_0，而是 **NVFP4（W4A4）**

v1 写「密集投影 Q6_K/Q8_0」是**张冠李戴**——那是 Flash-Next / Qwen4-35B-A3B 的 pack。我们的模型（Qwen3.8-27B）在 basalt 里的实际形态（`docs/precision/qwen38-27b.md` L10-27，①）：

| 张量 | 格式 | 计算 |
|---|---|---|
| MLP / GDN qkv / attention q,k,v,o | **NVFP4_PLANES**（E2M1 + UE4M3 per 16 + FP32 per matrix） | **prompt chunk 走 W4A4 FP4 tensor core**；decode 走 bf16 tensor core |
| 输出头 | F8_E4M3 行 | decode only |
| GDN a/b | BF16 | — |
| KV（27B） | fp16 64 KiB / int8 33 / **k8v5 29** / **nvfp4 18** KiB 每位置 | — |

**⇒ 同模型的真实对比是「IQ3_S 3-bit → int8 MMA」vs「NVFP4 4-bit → FP4 MMA」**：他们不但走 tensor core，还走**更高峰的 FP4 通路**，且激活也是 4-bit（W4A4）。

---

## 三、差距分解（③推算，待实测替换）

### 3.1 改用 per-token 墙钟（不依赖参数量与 FLOPs）

v2 早期用「有效算力 40 TFLOPS」作对比，**分母不干净**（总 FLOPs ÷ 只扣打分的墙钟），且隐含「27B」参数量假设（本仓 11.3 GiB ÷ ≈3.0 bpw ≈ **30B**，与 27B 不符）。**改用不依赖参数的 per-token 墙钟**：

| | 本仓 | Basalt |
|---|---|---|
| prompt tokens | 119,725 | 250,038 |
| 墙钟 | 245.3 s | 57.5 s |
| **per-token 墙钟** | **2.05 ms/token** | **0.23 ms/token** |
| 扣税后（−打分 0.35 s −搬页 0.15 s / chunk ⇒ −0.98 ms/token） | **1.07 ms/token** | 0.23（无此税） |

```
原始比（含税）     2.05 / 0.23 ≈ 8.9×
扣税后             1.07 / 0.23 ≈ 4.65×
硬件折算（5090/5080 ≈ 1.9×）⇒ 效率差 ≈ 2.4×
```

**两条必须随行**：① 硬件 1.9× 是**混用**（Basalt 走 FP4、我们走 INT8），FP4 单元的跨代比值可能 >1.9 ⇒ 效率差是**区间 2.4–3.1×**；② Basalt 的 250K 上下文比我们 120K 的 attention 成本更高，**对其不利**，故该比值偏保守。

### 3.2 1.05 s/chunk 的四块（③推算）

| 块 | 估计 | 性质 | Basalt 是否付 |
|---|---|---|---|
| GEMM（IQ3_S integer MMA + 3-bit 解包） | ≈0.50 s | 计算 | ✅ 付（FP4 MMA，更高效） |
| 逐 chunk 打分（刀6′ 节流后） | ≈0.35 s | **架构税** | ❌ prefill 不付 |
| 搬页（压力区） | ≈0.15 s | **架构税** | ⚠ **付，只是形态不同**（见 3.3） |
| attention / GDN | ≈0.05 s | 计算 | ✅ 付 |

**修正 v1 两处算术**：① `÷1.9 = 2,287` 与「1,900–2,300」区间不一致（1,900 对应 ÷2.3），v2 统一用 ÷1.9；② attention 上限改 0.05，使四项和 = 1.05，不再溢出。

### 3.3 「搬页 Basalt 不付」要精确化（LUMMY 修正）

Basalt 原文 L44：*prompt chunk「copies each layer's positions in RAM to the card once while the layers before it run」* ⇒ **它的 prefill 也付 copy，只是逐层流水藏进计算**；decode 付得更狠（`--kv-resident 200K` ⇒ **3.1 tok/s**）。

**正确表述**：不是「他们不付」，而是 **形态不同**——

```
我们：把税花在「页级选择」上 → decode 免税（65–72 tok/s），代价是可能丢细节
他们：把税花在「全量流」上 → decode 天价（3.1 tok/s），换来 bitwise 精确
```

**⇒ 这正是 Q6（bitwise 档）的价值所在，也说明两条路不是「谁更先进」。**

---

## 四、四个假设的现状

| # | 假设 | v1 状态 | v2 状态 |
|---|---|---|---|
| **H1** | IQ3_S 走 SIMT、吃不到 tensor core | ④中高 | **❌ 已翻案（源码实锤）** |
| **H2** | GEMM 占 prefill ≥70% | ④未知 | 仍未知（决定 A 路上限） |
| **H3** | 打分+搬页 = 0.5 s/chunk | ③推算 | 仍推算；**验证法要改**（见 4.1） |
| **H4** | 换 K-quant 后池缩到 60–80K | ③推算 | 成立但**已无关**（B 路出局） |

### 4.1 H3 的验证法有「甲-0b 陷阱」（LUMMY 修正，采纳）

v1 写「SCORE=0 臂差值即税」——但甲-0b 定案已证 **SCORE=0 会改变检索组成**（copy 轮 / tokenization 分叉），差值里混着选择差异引起的搬页与行为变化，**不是干净的打分成本**。

**改法**：§243 已有打分 kernel 实锤（175.6 ms × 轮数），**同一次 nsys 会话顺手把打分族 kernel 时长聚合出来**即可——三个假设（tensor 利用率 / GEMM 占比 / 打分时长）**一次会话全钉**。

### 4.2 基准的「机器级污染」必须声明（LUMMY 修正，采纳）

§249 L8482 挂账未收口：p0 **245.3 s vs 历史刀6 156.7 s（+56.5%）**，原因记为「机器级因素嫌疑」。

**⇒ 1.05 s/chunk 的绝对值带这个未解释系数；比例结构受影响小，但 Q2/Q3 必须同机同态一次跑完**，不得混用 12-06 前后跑次。

---

## 五、三条路重估（B 路出局）

| 路 | 做法 | 状态 |
|---|---|---|
| **A** | 不动格式：**MMQ tile 配置 sweep**（照 Basalt 的 `prefill_mmq_tiles_test --bench` 思路，按形状/格式建配置表）+ 削架构税 | ✅ **唯一在议程内的路** |
| ~~B~~ | 换 K-quant 解锁 tensor core | ❌ **动机崩塌**（本就在 tensor core） |
| ~~C~~ | 全换 K-quant / NVFP4 | ❌ 更不值（丢池、丢交付面） |

### 5.1 Q4 的代价要加重一级（TELE 补充，采纳）

v1 说「池缩到 110K ⇒ 刀5/刀6′ 口径重标」。**实际更重**：

```
交付口径 prompt = 120K
池缩到 ~110K ⇒ 120K > 池 ⇒ 整个交付口径（120K 三针格）直接变超池格
⇒ 429 / 深池税 / 1.9× 方差 全部提前进入交付面
⇒ 不是「性能口径重标」，是「交付面塌方」
```

**⇒ 判据先答业务问题：120K 交付是否硬约束。若是，B/C 路直接出局，与 1.4–1.6× 多诱人无关。**

（LUMMY 补充：池缩后 209K 上下文的超池比例 71%→90%，压力区更长，架构税占比上升，1.4–1.6× 是池缩前口径，实际净回报更低。）

---

## 六、正交性：哪些成果不受影响

| 成果 | 依赖 GEMM 类型 | 说明 |
|---|---|---|
| 页级 demote/restore（0.48–1.45 ms/页） | ❌ | 只与 KV 搬运有关 |
| 懒打分（2.774×） | ❌ | 只与「是否打分」有关 |
| 前缀复用 / 长锚（5.1×） | ❌ | cache 层 |
| 异步页流水（+32.4%） | ❌ | 调度层 |
| 压缩循环（209K → 63–76.6K） | ❌ | 会话层 |
| **池 122,880 与 120K 交付** | ✅ 间接 | 权重变胖 ⇒ 池缩 ⇒ **交付面塌方** |

---

## 七、Q1–Q6 的更新立场

| # | 问题 | 更新后立场 |
|---|---|---|
| **Q1** | 是否走 tensor core | **源码已答（走）**；ncu 只剩「运行时确认 + mma 利用率」——这个数直接决定 A 路上限 |
| **Q2** | GEMM 占比 | 家里 nsys；**口径锁死刀6′ 1.1 配置**（SELECT 71 的格），否则打分 2.81 s 会淹没 GEMM |
| **Q3** | 架构税 | **改用同会话 nsys 聚合**（不用 SCORE=0 差值，避甲-0b 陷阱）；两块各有已立靶（刀6′ final / 动态预算） |
| **Q4** | B 路值不值 | **B 路出局**：H1 翻案 + 交付面塌方 + 池缩后净回报更低 |
| **Q5** | A 路上限 | 取决「K-quant 辅助张量占比」；**H1 翻案后优先级下降**（MMQ 已覆盖 IQ3_S，A 路不再是「解锁」而是「调优」） |
| **Q6** | bitwise 档 | 见 §八 |

---

## 八、Q6：三态档位（LUMMY 形态修正，采纳）

Basalt 的 `--kv-resident` 不是「丢/不丢」二选一，而是**连续谱且永远 bitwise**（L45：「The output is bitwise the same as with every position on the card」）。我们的可选档应为**三态**：

| 档 | 机制 | decode 预估 | 精度 |
|---|---|---|---|
| **现行（页级）** | kept 1,024 页选择性恢复 | **65–72（②实测）** | 可能丢细节 |
| **中间** | `--kv-resident N` 位置留卡 + 其余页级 | 连续可调 | 部分精确 |
| **bitwise** | attention 原位读 host（= **L3**） | **≈8–10 tok/s**（③推算，待链路实测） | 逐位精确 |

**两条预注册判据**：

```
① bitwise 档 decode ≥5 tok/s（长文档审计的可用下限）
② 双档同题跑 + 输出 sha 对照 —— 量化「页级丢细节」的真实频率
   若多数任务两档一致 ⇒ 「可能丢」是理论风险，Q6 降级为 backlog
   若分叉频繁（如代码任务引错行）⇒ bitwise 是刚需
```

**办公室立场**：Q6 记 backlog，不立项；但**链路带宽测试（一条拷贝命令）应并入 §九 的验证批**——它同时决定 bitwise 上限与 L3 的可行性，成本 1 分钟。

**backlog 依赖链（LUMMY 补，采纳——防止以后直接跳到施工）**：

```
链路带宽实测（§九 批内，1 分钟）
  └─ ≥15 GB/s ⇒ bitwise decode 上限 ≥5 tok/s（判据①过线）
       └─ L3 微基准（1 天，≥3 GB/s，11-23 三方预登记在案）
            └─ L3 达标 ⇒ bitwise 档可施工
                 └─ 施工后才能跑「双档同题 sha 对照」（判据②）
                      └─ 对照结果决定 Q6 是刚需还是理论风险
```

**⇒ 判据②在 bitwise 档施工之前无法执行**：在链路数据出来前，「丢细节的真实频率」这个问题**悬置，谁也别先答**。

另：三态里的「resident N 中间态」对本仓**不是新东西**——`kept`/restore 本来就是动态形态的 resident；**三态的真实增量只有 bitwise 一档**（= L3 以「完整性档位」身份复活，与 11-23 被否的「性能押注 L3」形态不同，演化合理）。

---

## 九、零改码验证批（四条，一次实机夜跑完）

**执行顺序有讲究**：先拿 kernel 名单，再写 regex——本仓 MMQ 的实际符号可能带 `launch_mul_mat_q` / `NINFER_` 前缀，`regex:mmq` 未必命中。

```bat
:: 0) 先列全量 kernel 名单（后续 regex 的依据）
nsys profile -o prof_all <engine> <args>
nsys stats --report cuda_gpu_kern_sum prof_all.nsys-rep      :: 从这份名单里挑 mmq / 打分族符号

:: 1) tensor pipe 利用率（判 A 路上限，用上一步确认的符号）
ncu --metrics sm__pipe_tensor_cycles_active.avg.pct_of_peak_sustained_active ^
    --kernel-name regex:<名单里的符号> --launch-count 3 -o prof_tensor <engine> <args>

:: 2) GEMM / 打分族占比（同会话，锁刀6′ 1.1 配置：SELECT 71 的格）
nsys stats --report cuda_gpu_kern_sum prof_all.nsys-rep       :: GEMM 族 ÷ 墙钟；打分族 ÷ 墙钟

:: 3) 链路带宽（判 bitwise 上限）
（一次 pinned 大块 H2D，取 GB/s）

:: 4) 同机同态重跑 120K 基线 + 输出 sha 对照
```

**判据预注册（含中间带）**：

```
tensor pipe <30%   ⇒ tile sweep 有肉（**倍数待实测，不预填**）
tensor pipe 30–60% ⇒ 中间带：先做零成本 tile 配置表 sweep（照 Basalt 的
                     prefill_mmq_tiles_test --bench 做法），按 sweep 增益再分流
tensor pipe ≥60%   ⇒ GEMM 已接近本机上限，主靶转架构税（打分/搬页）
链路 <15 GB/s      ⇒ bitwise 档 decode <5 tok/s，Q6 直接出局
```

**第 4 条的判据（LUMMY 补，采纳）**：重跑时记录输出 **sha**

```
sha 与 §249 的 245.3 s 跑次一致、仅时间不同 ⇒ 「机器级因素」= 纯时延抖动（无行为分叉）
sha 不同                                  ⇒ 问题升级为行为变化，须先查
```

---

## 十、不确定项

| 项 | 状态 |
|---|---|
| Basalt 在 **5080 + dense 27B** 的实测 | **不存在**（社区 11 个 run 无 27B） |
| 4,345 tok/s 平移到 5080 | ③推算（÷1.9），未同机 |
| 本仓 GEMM/打分/搬页三分 | ③推算；**绝对值带 §249「+56.5% 机器因素」嫌疑** |
| 本仓 MMQ 的运行时分支（dp4a vs mma） | ④待 ncu——**源码只证明「内核在且分派在列」** |
| 硬件折算因子 | **未按精度路径区分**（FP4 vs INT8）⇒ 效率差写 **2.4–3.1× 区间**，不写单值 |
| 参数量 | 本仓 11.3 GiB ÷ ≈3.0 bpw ≈ **30B**，非 27B；per-token 口径已规避该假设 |
| bitwise 档 decode | ③推算（≈8–10 tok/s @Gen5 x16） |
| 「页级丢细节」的真实频率 | **未测**；且判据②须待 bitwise 档施工后才能执行（见 §八依赖链） |

---

## 十一、一句话

> **v1 的核心前提被自己的源码推翻：我们已有 integer tensor-core 内核且 `IQ3_S` 在分派表内（`ggml_mmq_iq3_s.cu` + L433），所以「换格式解锁 tensor core」这条 B 路不存在——但「运行时一定走 mma」仍待 ncu。**
> **真正的差距是「MMQ 的 tile 效率（约 2.4–3.1×，折算硬件后）」+「我们独有的架构税（约 1.5×）」——两个数各由一条 ncu / 一次 nsys 会话给出；在那两个数出来之前，任何「换内核」或「换格式」的施工都不该进议程。**

---

### 引用

- 本仓：`src/ops/linear/gguf/ggml_mmq_iq3_s.cu`（6 行）、`ggml_bridge.cu` L404 / L422-439、`ggml_bridge_mmq.cuh` L3；构建史 L109（vendored ggml）、L491（bridge 三路径）、L2522（IQ3_S 实载 11.3 GiB）、L8334（mmq OBJ）、§241（每页税）、§243（175.6 ms）、§249（245.3 s 与 +56.5% 嫌疑）、§260（205K/94% host、65–72）、§264、§265
- Basalt：`refs/basalt/docs/models/qwen38-27b.md` L31-59（KV 档位 / `--kv-resident` / 5090 实测表 / bitwise 句）；`docs/precision/qwen38-27b.md` L10-27（**NVFP4 W4A4**，v1 的 Q6_K/Q8_0 系误引）；`docs/models/index.md`（支持矩阵）；`docs/changelog/0.7.0.md`
- 同线：`审核-深池稳定与速度-现状对账与路线预判-四方讨论稿-CB-20261201.md`、`设计-三档驻留策略与动态restore预算-草案-CB-20261125.md`、`预登记-刀6尾部必打与final重算-调研-CB-20261125.md`
