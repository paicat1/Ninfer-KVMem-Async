# mmq_tiles — IQ3_S MMQ 列 tile 微基准

## 它测什么

对同一个 IQ3_S 矩阵乘（`mul_mat_q<GGML_TYPE_IQ3_S, J>`），在 J ∈ {16, 32, 64, 128} 四档列 tile 下测
**相对时延**，并做**跨 J 输出 bitwise 对照**（基准 = J=128）。

**不测**：绝对数值正确性、真实权重数值、端到端推理性能。

## 关键点：每档 J 的 launch 配置必须按该 J 重取

`launch_matrix<type,J>` 的网格与 shared 由 `MatrixLaunch` 决定。**只改 `J` 字段、其余继承启发式结果是错的**：
`I / threads / shared / stream_k` 都随 J 变化，`row_tiles / column_tiles / tiles / blocks / fixup` 也必须重算，
否则网格与 shared 错配（轻则慢，重则写越界/数值错）。

本 bench 的 `cfg_for_j(J)` 与引擎 `select_matrix_launch`（`src/ops/linear/gguf/ggml_bridge_mmq.cuh:47-57`）
用同一套公式，唯一区别是 J 由参数指定而不是启发式挑选：

```
config  = ggml_cuda_mmq_get_config(IQ3_S, J, false, cc)
shared  = mmq_get_nbytes_shared(config, cc)          // > device.sharedMemPerBlockOptin ⇒ 该档跳过
row_tiles    = ceil(rows / config.I)
column_tiles = ceil(cols / J)
tiles        = row_tiles * column_tiles
stream_k ?  waves = ceil(tiles / sm_count)
            efficiency = 100*tiles/(sm_count*waves)
            blocks = efficiency >= 90 ? tiles : sm_count
            fixup  = (tiles % blocks) != 0
          : blocks = tiles, fixup = false
fixup_bytes = fixup ? blocks * J * I * sizeof(float) : 0
```

CSV 的 `heuristic_J` 列 = 引擎启发式在该形状会选的 J，用来看"人工指定的 J 与引擎实际选择差多少"。

## 激活缓冲布局（2026-12-07 修正）

引擎权威公式（`src/ops/linear/gguf/ggml_bridge.cu:360-363`）：

```
matrix_activation_bytes(k, columns) = columns * (k / 128) * sizeof(block_q8_1_mmq) + 128 * sizeof(block_q8_1_mmq)
sizeof(block_q8_1_mmq) = 144 B     // 128 个 int8 + 16 B 头（d4 / ds4 / d2s6 三种布局共用同一段空间）
```

内核侧索引（`third_party/ggml-quants/src/ggml-cuda/mmq.cuh:919`）：

```
const int * by0 = y + ncols_y * (kb0 * qk / ne_block) * sz;   // sz = sizeof(block_q8_1_mmq)/sizeof(int) = 36
```

⇒ `36` 是 **int 个数**，不是字节数。旧版 bench 把激活缓冲写成 `columns*(k/128)*36` **字节**，
只有正确量的 1/4，必然越界读（OOB）。另：旧版 `cudaMemset(...,0,...)` 让所有输出恒为 0，
跨 J bitwise 对照退化成空检验。

本版：
- 分配 = `columns*(k/128)*144 + 128*144`（与引擎同式）；
- 每块 16 B 头填 8×half(1.0)（`0x00 0x3C` 重复）——对 D4(float) / DS4(half2) / D2S6(half) 三种解释都是有限正数；
- `qs[128]` 填确定性 int8 图案（`((b*37 + i*11 + 5) % 251) - 125`），保证输出非零；
- 尾块 slack 128 块覆盖内核"最后一个不完整列 tile 多读一个最宽 tile"的越界量（`ggml_bridge_internal.cuh:44-46` 自述）。

## 输入填充值的边界（验证范围）

- 权重：确定性字节图案，**不是**真实 IQ3_S 量化权重 ⇒ 本 bench 不做数值正确性判断。
- 计时有效性：MMQ 是整数核，时延与数据内容无关，填充值不影响相对时延结论。
- 跨 J bitwise 相等是**等价性**检查（同一数学在不同 tile 切法下是否逐位一致），不是"结果对不对"的检查；
  若不同 J 的累加顺序不同，理论上可能不等——出现不等时按"发现"记录，不得当作 bench 缺陷掩盖。

## 用法

```
mmq_tiles.exe --csv out.csv                     # 全量：3 形状 × 4 档 J
mmq_tiles.exe --csv one.csv --rows 512 --cols 2048   # 单形状（冒烟 / ncu 单点采集）
```

CSV 列：

```
J,I,threads,shared,stream_k,row_tiles,column_tiles,tiles,blocks,fixup,heuristic_J,rows,cols,ms,eq128
```

## 构建（独立 CMake 工程）

需要 MSVC 2022、Ninja、CUDA 13.3（nvcc）与 CMake；在已 `call vcvars64.bat` 的环境里执行：

```
cmake -G Ninja -S scripts\bench\mmq_tiles -B build-out\bench-mmq -DCMAKE_CUDA_ARCHITECTURES=120a
cmake --build build-out\bench-mmq
```

产物 `build-out\bench-mmq\mmq_tiles.exe`。

## 已知限制

1. 只覆盖 `GGML_TYPE_IQ3_S`、`k=4096` 固定；其他类型/k 需改常量。
2. 权重是填充字节 ⇒ 本 bench 只用于 tile 时延与跨 J 等价性。
3. 每档 J 只测 10 次取中位、warmup 3 次；跨进程方差未评估。
4. `ncu` 下逐 kernel 重放会放大时延，**ncu 数据只用于利用率/比率，不用于本 CSV 的 ms 对比**。
5. **跨 J bitwise 相等不保证，且 eq 列不能当正确性判据**：v2（清零 dst 后单次干净 launch）实测 eq 分布与 v1 完全相同
   （12 零 / 24 一）⇒ 差异**不是**跨 launch 累加污染，而是 J 模板化改变每列点积的累加顺序；`K_vram` 四档实测恒为 **256**
   （早前"K_vram 随 J 变"的解释已被 v2 数据推翻）。eq 仅作诊断输出。
