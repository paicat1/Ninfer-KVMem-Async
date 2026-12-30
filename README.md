# Ninfer-KVMem-Async

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![CI](https://github.com/paicat1/Ninfer-KVMem-Async/actions/workflows/ci.yml/badge.svg)](https://github.com/paicat1/Ninfer-KVMem-Async/actions/workflows/ci.yml)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D6)](#快速开始)
[![GPU](https://img.shields.io/badge/GPU-RTX_5080_16GB-76B900)](#项目定位)
[![CUDA](https://img.shields.io/badge/CUDA-13.3-76B900)](#从源码构建)

在 16 GB 消费级显卡上运行 27B 模型，做长上下文 Agent 会话。核心路线是 KVMem 虚拟化 + 异步页流水：KV 分层驻留，页搬运与解码并行，让超池上下文可用且尽量不拖慢解码。

> English: [README.en.md](README.en.md)  
> 完整历史长版（归档）：[docs/07-归档/README-full-20261226.md](docs/07-归档/README-full-20261226.md)  
> 逐轮证据与决策链：[docs/ninfer-kvmem-项目构建史.md](docs/ninfer-kvmem-项目构建史.md)

## 项目定位

- 目标硬件：RTX 5080 16 GB + 128 GB RAM（Windows）。
- 目标负载：27B 模型、256K 逻辑上下文、长会话 Agent 工作流。
- 核心问题：百万 token KV 原生放不下（约 32 GiB），需要“放得下 + 搬得动 + 不答错”。
- 方案分层：KVMem 负责 KV 放置与召回；异步页流水负责页搬运与解码重叠。

## 当前状态（2026-12-26）

| 项目 | 当前值 |
|---|---|
| 现役引擎 | `DDBBB3E8`（`engine/self-built-20261008/ninfer-serve.exe`，691,300,352 B） |
| 引擎基线 | `line-coder390 @ 3ce2392`（发布快照 `engine-main @ c5afa64`） |
| 默认模型档 | SWIFT-1.5 IQ3_S（`--model-id swift-1.5-qwen3.8-27b-gsq-rco-iq3s`） |
| 投机模式 | MTP（`--spec mtp`，`--draft-tokens 3`）；DFlash2 可切换（`--spec dflash2`） |
| 上下文 / 池 | 逻辑 262,144；`--kv-capacity 115200`；`NINFER_KV_WINDOW=122880`；`NINFER_KV_RETRIEVE=34560` |
| KV 档位 | `rk8v4`（默认） |
| 服务地址 | `http://127.0.0.1:8094/v1`（OpenAI 兼容，单并发） |
| 最近修复 | D 修复：KV 打分范围从进程高水位改为请求自身历史 `N_self`（`NINFER_KV_SCORE_REQUEST_SCOPE=1` 默认开启） |

> 状态以 `engine_registry.json` 与 `evidence/starts/start_contract.json` 为准；本表随开发更新替换，不累加历史条目。

## 实测亮点

| 指标 | 当前实测值 | 说明 |
|---|---|---|
| decode 吞吐 | 154.9–202.6 tok/s | 核显通道；依模型/投机头而定 |
| 高速池（显存热 KV） | 40,960–126,976 token | 依模型/投机头/通道而定 |
| 逻辑上下文 | 256K | 池外 KV 下放 host |
| prefill | 1.5–2.2k tok/s | 超池召回被流水化吸收 |
| 视觉 | 26.9 s/图（CPU 编码） | 视觉塔嫁接件可用 |
| 并发 | 1 | KVMem 环约束 |

以上为项目实测记录，跨平台/跨代际 PCIe 数据不直接对比；完整条件与证据见构建史与 `baselines/`。

## 环境要求

- 系统：Windows 10/11 x64；单卡 NVIDIA 16 GB 起步（标定件 RTX 5080）
- 构建（仅自编引擎时需要）：Visual Studio 2022（`vcvars64.bat`）、CUDA 13.3、vcpkg（`x64-windows`）、Ninja
- 运行时：Python 3.10+；`pip install -r requirements.txt`
- 模型与引擎产物：`models/*.ninfer`、`engine/self-built-20261008/ninfer-serve.exe`（均不入库，需自备或自编）

自检（逐项列出缺什么）：

```bat
python quickstart_check.py
```

## 快速开始

### 1. 准备引擎

优先使用现成引擎产物（见 `engine/` 本地部署目录与发布记录）；或从源码构建：

```bat
git clone -b engine-main https://github.com/paicat1/Ninfer-KVMem-Async.git engine-src
```

构建前校验（必须有输出）：

```bat
findstr CMAKE_CUDA_ARCHITECTURES src-tree\fusion-engine-src\CMakePresets.json
```

然后执行构建脚本（Windows / VS2022 / CUDA 13.3 / vcpkg）：

```bat
build\s6_1208a.bat
```

产物验收：

```bat
cuobjdump --list-elf engine\self-built-20261008\ninfer-serve.exe
```

### 2. 启动服务

推荐使用启动器（会注入 KV 环境变量与当前配置档）：

```bat
启动器.bat
```

也可命令行启动（示例为当前 SWIFT/MTP 档，参数以启动器输出为准）：

```bat
set NINFER_KV_WINDOW=122880
set NINFER_KV_SINK=5120
set NINFER_KV_RETRIEVE=34560
set NINFER_KV_RING=1
set NINFER_HOST_PAGEABLE=1
set NINFER_KV_REUSE_HOSTBACKED=1
set NINFER_KV_SCORE_REQUEST_SCOPE=1

engine\self-built-20261008\ninfer-serve.exe ^
  --host 127.0.0.1 --port 8094 ^
  --model "J:\models\gguf\swift15_iq3s_mtp.ninfer" ^
  --model-id swift-1.5-qwen3.8-27b-gsq-rco-iq3s ^
  --kv-capacity 115200 --max-context 262144 ^
  --spec mtp --draft-tokens 3 ^
  --kv-dtype rk8v4 --kv-window 122880 --cuda-graph-allowance-mib 64 ^
  --host-kv-mib 16384 --max-private-continuations 1 --max-concurrency 1 --max-shared-prefixes 1 ^
  --prefill-chunk 512 --default-thinking-budget 16000 --default-reasoning-effort high ^
  --default-max-tokens 32768 --presence-penalty 0 --temperature 0.7 --top-p 0.9 --top-k 20 ^
  --wddm-budget-arithmetic-only --vision --vision-residency overlay --recover-invariant-failures
```

### 3. 验证

```bat
curl http://127.0.0.1:8094/v1/models
```

## 模型档位（当前）

| 档位 | 双头件 | MTP（池 / decode / 接受率） | DFlash2（池 / decode / 接受率） |
|---|---|---:|---:|
| Coder390 | `Qwen3.8-27B-Coder390-MTP+DFlash2.ninfer` | 86,016 / 154.9 tok/s / 64.2% | 40,960 / 194.4 tok/s / 62.1% |
| SWIFT-1.5 | `swift15_iq3s_mtp+dflash2.ninfer` | 126,976 / 138.1 / 56.6% | 90,112 / 186.0 / 57.6% |
| GSQ-RCO IQ3_S | `gsq_iq3s_dual.ninfer` | 126,976 / 152.7 / 64.3% | 90,112 / 202.6 / 59.3% |

说明：上表为核显通道实测；`--spec` 在同一双头件内切换 MTP / DFlash2。DFlash2 吞吐更高，但池更小。

## 关键约束

- **并发固定 1**：KVMem 环架构约束，`--max-concurrency > 1` 不支持。
- **KV 六开关不能缺**：缺 `NINFER_KV_WINDOW` 会拒启；缺其它项可能出现“能跑但静默答错”。
- **池策略**：对外部署按“池 ≥ 预期最大 prompt”；小池超池可做研究，但中段答案需按未核实处理并核对 `kvmem_score` 证据。
- **慢态/挂死风险**：存在时段性慢态与空闲后首请求挂死的已知风险，现象与规避见 FAQ / 构建史。

## 仓库结构

| 路径 | 说明 |
|---|---|
| `build/` | 构建脚本、补丁、产物清单 |
| `docs/` | 构建史、调研、审核、教程、归档 |
| `engine/` | 本地引擎产物部署目录（不入库） |
| `engine-src/` | 引擎源码工作副本（不入库） |
| `models/` | 本地模型文件（不入库） |
| `patches/` | 引擎补丁 |
| `scripts/` | 探针、基准、启动与诊断脚本 |
| `tools/` | 诊断与工程工具 |
| `ninfer_launcher.py` | GUI 启动器 |

## 文档入口

- [快速上手](docs/00-入口与说明/快速上手-自助路径.md)
- [文档索引](docs/INDEX.md)
- [项目构建史（完整证据链）](docs/ninfer-kvmem-项目构建史.md)
- [启动参数与配置档](docs/01-构建与发布/引擎启动参数与配置档-20261014.md)
- [FAQ：死亡谷/慢态](docs/00-入口与说明/FAQ-死亡谷-20261016.md)
- [异步页流水技术说明（公开版）](docs/00-入口与说明/公开说明-异步页流水原理与改进-CodeBuddy-20261015.md)
- [异步页流水 PPT](docs/99-附件/异步页流水-技术说明.pptx)

## 上游与致谢

本项目建立在 NInfer / KVMem / Bonsai 相关上游工作之上，并在此基础上做了 Coder390 上车、KVMem 长上下文工程化、异步页流水、观测与基准体系等工作。

- 引擎基座：Neroued/ninfer
- 融合引擎 / KVMem 环：1314521gjy/ninfer-fusion-kvmem、tancau/ninfer-kvmem-ring、kvmem/kvmem-qw3
- 官方对照：kvmem/kvmem
- 模型与量化链：Merkyor / nerkyor、沈三殊（shensanshu）

详细归属与时间线见构建史与归档 README。

## 许可证

本仓库采用 [Apache-2.0](LICENSE)。第三方组件与模型遵循其各自许可证，见 [NOTICE.md](NOTICE.md)。