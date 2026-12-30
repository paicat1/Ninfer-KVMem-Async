# Ninfer-KVMem-Async

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![CI](https://github.com/paicat1/Ninfer-KVMem-Async/actions/workflows/ci.yml/badge.svg)](https://github.com/paicat1/Ninfer-KVMem-Async/actions/workflows/ci.yml)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D6)](#quick-start)
[![GPU](https://img.shields.io/badge/GPU-RTX_5080_16GB-76B900)](#overview)
[![CUDA](https://img.shields.io/badge/CUDA-13.3-76B900)](#1-prepare-the-engine)

Run a 27B model on a 16 GB consumer GPU for long-context agent sessions. The core stack combines KVMem virtualization with an async page pipeline: KV is tiered across GPU/host memory, page movement overlaps decode, and over-pool contexts stay usable without stalling decode as much.

> 中文: [README.md](README.md)  
> Full archived long-form README: [docs/07-归档/README-full-20261226.md](docs/07-归档/README-full-20261226.md)  
> Full evidence/decision log: [docs/ninfer-kvmem-项目构建史.md](docs/ninfer-kvmem-项目构建史.md)

## Overview

- Target hardware: RTX 5080 16 GB + 128 GB RAM (Windows).
- Target workload: 27B model, 256K logical context, long-running agent sessions.
- Core problem: million-token KV does not fit natively (~32 GiB); the system must fit it, move it, and keep answers grounded.
- Layering: KVMem handles KV placement/recall; the async page pipeline overlaps page movement with decode.

## Current Status (2026-12-26)

| Item | Current value |
|---|---|
| Active engine | `DDBBB3E8` (`engine/self-built-20261008/ninfer-serve.exe`, 691,300,352 B) |
| Engine baseline | `line-coder390 @ 3ce2392` (published snapshot `engine-main @ c5afa64`) |
| Default model profile | SWIFT-1.5 IQ3_S (`--model-id swift-1.5-qwen3.8-27b-gsq-rco-iq3s`) |
| Speculative mode | MTP (`--spec mtp`, `--draft-tokens 3`); DFlash2 switchable (`--spec dflash2`) |
| Context / pool | Logical 262,144; `--kv-capacity 115200`; `NINFER_KV_WINDOW=122880`; `NINFER_KV_RETRIEVE=34560` |
| KV dtype | `rk8v4` (default) |
| Service endpoint | `http://127.0.0.1:8094/v1` (OpenAI-compatible, single concurrency) |
| Recent fix | D fix: KV scoring range changed from process high-watermark to request-local history `N_self` (`NINFER_KV_SCORE_REQUEST_SCOPE=1` on by default) |

> Status source of truth: `engine_registry.json` and `evidence/starts/start_contract.json`. This table is updated in place as development moves; no historical accumulation.

## Measured Highlights

| Metric | Current measured value | Notes |
|---|---|---|
| Decode throughput | 154.9–202.6 tok/s | iGPU display path; depends on model/spec head |
| Hot KV pool (GPU) | 40,960–126,976 tokens | Depends on model/spec head/path |
| Logical context | 256K | KV beyond pool spills to host |
| Prefill | 1.5–2.2k tok/s | Over-pool recall absorbed by pipelining |
| Vision | 26.9 s/image (CPU encode) | Vision-grafted build |
| Concurrency | 1 | KVMem ring constraint |

These are project measurements. Do not compare numbers across platform/PCIe-generation boundaries; see build history and `baselines/` for conditions and evidence.

## Requirements

- OS: Windows 10/11 x64; one NVIDIA GPU with at least 16 GB (reference build: RTX 5080)
- Build only (needed just to compile the engine): Visual Studio 2022 (`vcvars64.bat`), CUDA 13.3, vcpkg (`x64-windows`), Ninja
- Runtime: Python 3.10+; `pip install -r requirements.txt`
- Local artifacts not tracked in git: `models/*.ninfer` and `engine/self-built-20261008/ninfer-serve.exe` (bring your own, or build from source)

Self-check (lists whatever is missing):

```bat
python quickstart_check.py
```

## Quick Start

### 1. Prepare the engine

Use an existing engine build (see local `engine/` deploy dir and release records), or build from source:

```bat
git clone -b engine-main https://github.com/paicat1/Ninfer-KVMem-Async.git engine-src
```

Pre-build check (must produce output):

```bat
findstr CMAKE_CUDA_ARCHITECTURES src-tree\fusion-engine-src\CMakePresets.json
```

Build (Windows / VS2022 / CUDA 13.3 / vcpkg):

```bat
build\s6_1208a.bat
```

Validate the binary:

```bat
cuobjdump --list-elf engine\self-built-20261008\ninfer-serve.exe
```

### 2. Start the service

Recommended: launcher (injects KV env vars and the current profile):

```bat
启动器.bat
```

Or CLI (example = current SWIFT/MTP profile; use launcher-generated command as source of truth):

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

### 3. Verify

```bat
curl http://127.0.0.1:8094/v1/models
```

## Model Profiles (Current)

| Profile | Dual-head bundle | MTP (pool / decode / accept) | DFlash2 (pool / decode / accept) |
|---|---|---:|---:|
| Coder390 | `Qwen3.8-27B-Coder390-MTP+DFlash2.ninfer` | 86,016 / 154.9 tok/s / 64.2% | 40,960 / 194.4 tok/s / 62.1% |
| SWIFT-1.5 | `swift15_iq3s_mtp+dflash2.ninfer` | 126,976 / 138.1 / 56.6% | 90,112 / 186.0 / 57.6% |
| GSQ-RCO IQ3_S | `gsq_iq3s_dual.ninfer` | 126,976 / 152.7 / 64.3% | 90,112 / 202.6 / 59.3% |

Notes: measured on the iGPU display path; `--spec` switches MTP/DFlash2 inside the same dual-head bundle. DFlash2 is faster but uses a smaller pool.

## Key Constraints

- **Concurrency is fixed to 1**: KVMem ring architectural constraint; `--max-concurrency > 1` is not supported.
- **All 6 KV env switches are required**: missing `NINFER_KV_WINDOW` is rejected; missing others can look runnable but produce silently wrong answers.
- **Pool policy**: for external deployment use “pool >= expected max prompt”; small-pool over-pool runs are research-only and mid-context answers must be treated as unverified with `kvmem_score` evidence checked.
- **Slowdown/hang risk**: known periodical slowdown and possible first-request hang after idle exist; see FAQ/build history for symptoms and mitigations.

## Repository Layout

| Path | Description |
|---|---|
| `build/` | Build scripts, patches, artifact manifest |
| `docs/` | Build history, research, audits, tutorials, archive |
| `engine/` | Local engine deploy dir (not tracked) |
| `engine-src/` | Engine source working copy (not tracked) |
| `models/` | Local model files (not tracked) |
| `patches/` | Engine patches |
| `scripts/` | Probes, benchmarks, launch/diagnostic scripts |
| `tools/` | Diagnostic and engineering tools |
| `ninfer_launcher.py` | GUI launcher |

## Docs

- [Quick start](docs/00-入口与说明/快速上手-自助路径.md)
- [Docs index](docs/INDEX.md)
- [Build history (full evidence chain)](docs/ninfer-kvmem-项目构建史.md)
- [Launch params & config profiles](docs/01-构建与发布/引擎启动参数与配置档-20261014.md)
- [FAQ: slowdown / “death valley”](docs/00-入口与说明/FAQ-死亡谷-20261016.md)
- [Async page pipeline (public technical note)](docs/00-入口与说明/公开说明-异步页流水原理与改进-CodeBuddy-20261015.md)
- [Async page pipeline slides](docs/99-附件/异步页流水-技术说明.pptx)

## Upstream & Acknowledgements

This project builds on NInfer / KVMem / Bonsai-related upstream work, and adds Coder390 bring-up, long-context KVMem engineering, async page pipeline, and measurement/benchmark tooling.

- Engine base: Neroued/ninfer
- Fusion engine / KVMem ring: 1314521gjy/ninfer-fusion-kvmem, tancau/ninfer-kvmem-ring, kvmem/kvmem-qw3
- Official reference: kvmem/kvmem
- Models and quantization chain: Merkyor / nerkyor, 沈三殊 (shensanshu)

See build history and the archived README for detailed attribution and timeline.

## License

This repository is licensed under [Apache-2.0](LICENSE). Third-party components and models follow their own licenses; see [NOTICE.md](NOTICE.md).