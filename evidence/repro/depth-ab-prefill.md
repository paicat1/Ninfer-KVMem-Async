# DEPTH A/B 复现件（prefill 冷预填三臂）

## 条件

- 引擎：`build-out\build-1208b\apps\ninfer-serve.exe`，sha16 `A3D3E72AED46B913`
- 起服：`scripts\engine_ctl.ps1 -Action start ... -Port 8094 -Pool 122880 -Depth 2 -Graph 64 -KvDtype rk8v4`
- 唯一变量：`NINFER_ASYNC_DEMOTE` / `NINFER_ASYNC_DEMOTE_DEPTH`
- 探针：`work\data\ab\probe.py`（urllib POST `/v1/chat/completions`，`max_tokens=16`，`temperature=0`，语料=固定重复段落，长度 575,629 / 322,141 字符）

## 运行记录

- 臂1 `ASYNC_DEMOTE=1 DEPTH=2`：P1 126,600 tok / 206.4s；P2 70,872 tok / 187.7s、184.0s
- 臂2 `ASYNC_DEMOTE=1 DEPTH=1`：P1 126,600 tok / 204.3s；P2 70,872 tok / 186.0s、185.2s
- 臂3 `ASYNC_DEMOTE=0`：P1 126,600 tok / 205.6s；P2 70,872 tok / 186.5s、186.6s

原始 JSONL：`work\data\ab\arm{1,2,3}.jsonl`（本轮 work 内，不入库）
