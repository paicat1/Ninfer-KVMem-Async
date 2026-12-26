# -*- coding: utf-8 -*-
"""Ninfer-KVMem-Async 启动器（本线：异步页流水 + KVMem 环；三模型 Qwen3.8-27B / Swift-1.5 / GSQ-RCO IQ3_S）

用途：点选参数 → 实时预览启动命令 → 起服（可见窗口，关窗=停服）→ 就绪自测。
零外部依赖（仅 Python 自带 tkinter / urllib / json / subprocess）。

对照施工方案：
  · S1 起服：当前默认 = SWIFT + MTP k3 @115.2k（= PRESET ② 路线2 生产档；DFlash2 d5 @80k 保留为速度基线）；
    构造出的参数以 build_command 为准，预览显示的是 env_for_launch 的实际注入值。
  · S2 就绪判据：判活必须真发请求（/v1/models 200 ≠ 能服务）
  · 参数铁律：KVMem 环境变量自动注入；--max-shared-prefixes 1（2026-11-24 起，原 0）/ --max-concurrency 1 强制

版本：v1（覆盖起服 + 自检/就绪自测）。
沿革补：DFlash2 档位 d1-d15（与 MTP 互斥联动）。2026-11-08 起三模型均为双头件
      （MTP + DFlash2 同一文件，--spec 选头），spec=d* 自动套 <model>_dflash2 档并强制
      arith=on：C390-DF2 上限 40,960 / S15-DF2 与 GSQ-DF2 上限 90,112（graph64 口径）。
沿革：本文件最初为前序 Bonsai 线所写；2026-10-09（P0）迁移到 Coder390，2026-10-10 按用户裁决
      清除全部 Bonsai 口径（档位 / 脚本 / UI 文本），本线不再保留任何 Bonsai 引用。

==== 2026-10-18 真实性整改（用户令"全部整改/整理正确启动器"）====
背景：启动器展示层四类失信被用户逐层揭穿——① 引擎标签写死"现役(20261008)"与实际内容
      （10/15 S13 件，= lineage/I3b_step13 同 sha 322A972D）长期脱节；② registry 8 条中
      2 条（v2_27dc746 / V2+overlay64K）指向的 _safety_backups/exe_lineage_20261013/
      目录已不存在=死项；③ ENGINE_OPTIONS 死常量+注释谎言（"下拉只留 self"，实际下拉 registry
      8 条）且选不到时静默 fallback；④ 进程探测只认进程名（生产件/sym 实验件同名，下午
      15:47-16:17 sym 废件冒充生产件绿灯，用户被界面欺骗近 1 小时）。
整改（本版）：engine_display 每条附**文件实况**（mtime+大小；件不存在=显式⚠，不再静默）；
      进程探测明示"进程名分辨不了件"+权威源指向。
未做（挂账待后续）：sha 级实时指纹（1.27GB 全文件哈希开销大，mtime+size 为当前真实层）。
2026-12-26：现役位 sha16 校验已加（_exe_guard 校验 ENGINE_SELF_SHA16=DDBBB3E8ECA7F128；按 mtime+size 缓存，避免每次重算）。
2026-10-19：死项一律**删除**不做置灰——ENGINE_PREV（目录不存在）与 ENGINE_OPTIONS（全文无引用）
      两个死项已删除；registry 现存 6 条经路径实测全部存活。
"""

import json
import io
import hashlib
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import urllib.request
import urllib.error

# ---------------------------------------------------------------
# 常量：路径与基础参数
# ---------------------------------------------------------------
ROOT        = os.path.dirname(os.path.abspath(__file__))          # 项目根（便携：不写死盘符）
ENGINE      = os.path.join(ROOT, "engine", "ninfer-serve-120a.exe")            # 官方成品（无 Design C）
ENGINE_DIR  = os.path.dirname(ENGINE)
# ⚠ 2026-10-17 修（TELE 第十七轮 B1）：原指向 engine\self-built-20261008\ninfer-serve.exe，
#   该文件已在 T2 清理中被处置（与 lineage\G2 同 sha）⇒ **启动器曾会直接起服失败**。
#   现改为谱系末端件（MANIFEST 末端、与在役 sha 322A972D 同件）。
# 2026-10-17 恢复：本行原指向 engine\self-built-20261008\ninfer-serve.exe；该文件被误删后我先改成谱系件，
#   但**正确修法是恢复文件**（已用同 sha 的 lineage\G2_default_depth1.exe 逐字节拷回）⇒ 指针一并改回原路径，行为不变。
# 2026-11-27（乙）：曾指向 B 计划件。
# 2026-12-11（5C976DFB 转正）：改指现役位 engine\self-built-20261008\ninfer-serve.exe
#   （5C976DFBBDB7E8E1，691,231,744 B；步长/rows 修复 + 分段打点）；build-1208b 实件为 108016D2（12-06 旧件）。
#   换代链：108016D2（12-06）→ E73A1558（12-09 11:36）→ A03182D0（12-09 19:15）→ 5C976DFB（12-11 20:05 起）→ 9F21AE87（12-12 11:24 起）。
# 2026-12-12（9F21AE87 转正）：req#160 scatter 500 根因修复件上位（MTP overlay chunk 边界 off-by-one；
#   交叉审核双侧收敛：原条件重放 312 msgs/media 23/200K done+scatter-shape 0，详构建史 §280）。
ENGINE_SELF = os.path.join(ROOT, "engine", "self-built-20261008", "ninfer-serve.exe")   # 在役 DDBBB3E8ECA7F128
ENGINE_SELF_SHA16 = "DDBBB3E8ECA7F128"   # 2026-12-26 现役位 sha256[:16]（D 修复件；_exe_guard 校验）
_ENGINE_SHA_CACHE = {}


def _engine_file_sha16(path):
    """现役位 sha16（按 mtime+size 缓存；691MB 全文件只在换件后算一次）。"""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    cached = _ENGINE_SHA_CACHE.get(key)
    if cached is not None:
        return cached
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(8 * 1024 * 1024), b""):
                h.update(chunk)
    except OSError:
        return None
    val = h.hexdigest().upper()[:16]
    _ENGINE_SHA_CACHE.clear()
    _ENGINE_SHA_CACHE[key] = val
    return val
# 2026-12-14（0a85319c 转正）：现役位更新为 schema 版
# 2026-12-18（e1752405 转正）：现役位更新为 ring 恢复顺序 + KV 截断 clamp 版（c57438c）
# 2026-12-22（5E8D15D1 转正）：现役位更新为 定A 版（verified 判据回归 restore 轴，c57438c + 判定式）
# 2026-12-23（FACF1D19 转正）：现役位更新为 R2 500 修法版（drain_pending_demotes at finish/abort，build -46-g7d6af46-dirty）
# 2026-12-26（DDBBB3E8 转正）：现役位更新为 D 修复版（KV 打分扫描范围由进程高水位改为请求自身历史 N_self；开关 NINFER_KV_SCORE_REQUEST_SCOPE=1，默认 0，启动器 KV_ENV 已下发 =1；诊断 NINFER_KV_SCORE_SCOPE_DIAG=1）
# 2026-10-31：16 个 DLL（libcurl/z/cublas/avcodec…）只在 self-built-20261008\；lineage\ 件零 DLL。
# 启动器直跑 lineage\*.exe 时必须把 DLL 目录放进 PATH，否则加载器报 libcurl.dll / z.dll 缺失。
DLL_DIR = os.path.join(ROOT, "engine", "self-built-20261008")
# ENGINE_PREV（engine\self-built\ninfer-serve.exe）已于 2026-10-19 删除：该目录本线不存在，属死项；
# 按用户令死项一律删除、不做置灰。
# 2026-10-10 用户裁决后的收口：下拉只留【自编·现役】一项。原三项的两个问题：
#   · self_prev（engine\self-built\ninfer-serve.exe）—— **该目录本线不存在**，选中只会报"未找到引擎"（死项）；
#   · official（engine\ninfer-serve-120a.exe）—— 文件在，但 P0b 已裁定本线统一用 self-built：
#     它含 Design C（思考停止强制进 answer）而官方件没有 -> 行为路径不同，混用污染 A/B 对照；
#     且官方件是否支持 rk2v4-e8 / --spec mtp 从未验证（选了可能是第二个坑）。
#   ENGINE_PREV 与 ENGINE_OPTIONS 均为死项，2026-10-19 已删除；ENGINE 保留（供 ENGINE_DIR 取 engine\ 根）。
# 2026-10-18 注记：本常量定义后**全文无人引用**
# （实际下拉来源 = engine_registry，见 load_engine_registry/_registry_seed）——原注释
# "下拉只留自编现役一项"与实际（registry 4 条）不符，属失信描述，已在此勘误。
# 保留仅为历史锚，禁止再按它的注释做判断。
# ENGINE_OPTIONS 已于 2026-10-19 删除：定义后全文无人引用（实际下拉来源 = engine_registry），属死常量。

# ---------------------------------------------------------------
# 引擎登记册（2026-10-13 用户令）：重要版本引擎的"标注 + 选择 + 基线对比"。
#   用途：把有代表性的引擎版本（如"谷深但均速/极速好"、"无极速但稳"）登记下来，
#   下拉里直接选、直接起服对比；同类迭代收敛后可把旧的标为【已归档】（replaced_by=新条目）。
#   持久化：engine_registry.json（本文件同目录；缺失自动种子 + 落盘）。
# 字段：label=显示名 / path=exe 路径 / tags=短标注（列表）/ note=说明 /
#       status=基线|候选|已归档 / added=登记日 / replaced_by=被谁替代（归档时填）
# ---------------------------------------------------------------
ENGINE_REGISTRY_PATH = os.path.join(ROOT, "engine_registry.json")


def _registry_seed():
    # 2026-10-19 整理（用户令"整理启动器：引擎下拉/异步深度/场景与引擎关系"）：
    #  ① 现役三件置顶（sym3 生产=对外 RC1 / offi 判决件 / S13 历史受控件），label 短化（下拉一眼可读），
    #     tags ≤4 个关键性质；note 精确但不再轰炸；
    #  ② 4 条 I3b 中间调试件 + H1 回滚锚 status→"已归档"（历史价值保留，退出常用视野）；
    #  ③ label/时间/大小等冗长实况不再拼进下拉（见 engine_display），选中件实况在状态行展示。
    _VARIANTS = os.path.join(ROOT, "engine", "variants")
    return [
        {"label": "★★★现役 · DDBBB3E8（2026-12-26 · D 修复：KV 打分范围改请求自身历史 N_self）",
         "path": ENGINE_SELF,
         "tags": ["现役", "DDBBB3E8", "D-scope", "N_self"],
         "note": "2026-12-26 转正。sha16 DDBBB3E8ECA7F128，size=691,300,352 B；source=engine-src D 修复（kvmem_score.h +116/−3、text.cpp +8、prefill.cpp +13；NINFER_KV_SCORE_REQUEST_SCOPE=1 开、默认 0；SCOPE_DIAG 诊断）；replaced=FACF1D19。验证：段1 C156 等价（366 值同、Σcompute −0.3255%）；段2 target1 492.172s vs 907.93s（−45.8%）；段3 needle 两臂 6/6（Pool 32768）。",
         "status": "生产", "added": "2026-12-26", "replaced_by": "",
         "preset": "⑤ Coder390 · MTP k3（84k · 实机口径）"},
        {"label": "已归档 · FACF1D19（2026-12-23 · R2 500 修法：finish/abort 收割 pending demote）",
         "path": os.path.join(ROOT, "engine", "lineage", "ninfer-serve-FACF1D19-20261223.exe"),
         "tags": ["已归档", "FACF1D19", "R2-500-fix", "drain-pending-demote"],
         "note": "2026-12-23 转正。sha16 FACF1D190DF9BA33，size=691,264,512 B；source=engine-src 81b90cf（c57438c + 定A 7d6af46 + R2 500 修法：drain_pending_demotes at finish/abort；build engine-rc1-7e14453-46-g7d6af46-dirty）；replaced=5E8D15D1。2026-12-26 退位（replaced_by=DDBBB3E8）；归档副本 engine\\lineage\\ninfer-serve-FACF1D19-20261223.exe。",
         "status": "已归档", "added": "2026-12-23", "replaced_by": "DDBBB3E8",
         "preset": ""},
        {"label": "★offi · 官方链 14.44 + 符号（判决件 · 20261019）",
         "path": os.path.join(ROOT, "engine", "lineage", "ninfer-serve-RC3.exe"),
         "tags": ["判决件", "官方链", "符号", "384×sm_120a"],
         "note": "D 项攻关件：官方链 s6_1208a.bat 原样 + env /Zi + LINK=/DEBUG（独立目录 build-d1208a）。"
                 "sha 3543AD18…，exe 1.28GB，pdb 226.7MB。Gen5+外压400 = 44.5 谷但完成（卡死未复现）——"
                 "与 S13 唯一差=符号链接 ⇒ 卡死元凶=符号链接缺失（布局敏感假说的实证角）。",
         "status": "判决件", "added": "2026-10-19", "replaced_by": "", "preset": ""},
        {"label": "★★sym3 · 对外分发件（RC2 · 新构建链 + 符号 · 20261018）",
         "path": os.path.join(ROOT, "engine", "lineage", "ninfer-serve-RC2.exe"),
         "tags": ["对外", "新链", "符号", "384×sm_120a"],
         "note": "对外分发正身（对外名 RC1）：2026-10-18 编（build_sym.ps1 同参重编源码 be2c0f9）。sha16 9453FFC6…，exe 1.28GB。"
                 "Gen5+外压400 = 41 谷但完成；Gen4+400 = 165 基本健康。与 S13 行为等价（三档 sha 逐字同、速度差 ≤0.6%）。"
                 "注：不含刀5（懒打分）——要那套收益请选顶部现役件。",
         "status": "生产", "added": "2026-10-18", "replaced_by": "", "preset": ""},
        # 2026-10-31 用户令：启动器只留可用三件（S13 / offi / sym3）；H1 + I3b×4 归档件已从下拉移除
        # （文件仍留在 engine\lineage\，需要时可按路径直指，但不占下拉、避免"选了却忘了它是归档件"）。
    ]


def load_engine_registry():
    try:
        with open(ENGINE_REGISTRY_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list) and data:
            return data
    except (OSError, ValueError):
        pass
    registry = _registry_seed()
    save_engine_registry(registry)
    return registry


def save_engine_registry(registry):
    try:
        with open(ENGINE_REGISTRY_PATH, "w", encoding="utf-8", newline="\n") as handle:   # 2026-10-13: 固定 LF（防跨写 EOL 抖动）
            json.dump(registry, handle, ensure_ascii=False, indent=2)
    except OSError:
        pass


def engine_display(entry):
    # 2026-10-19 整理（用户令"引擎说明太复杂"）：下拉只留【短 label + 状态/性质标签】；
    # 冗长的件实况（时间/大小/sha）不再拼进下拉文本，改由 _on_engine_select 在状态行展示。
    bits = list(entry.get("tags") or [])
    status = entry.get("status") or "候选"
    if status and status != "现役":
        bits.insert(0, status)
    suffix = ("｜" + "·".join(bits)) if bits else ""
    # 边界：mtime 在 GUI 生命周期内不变 ⇒ display 稳定、_engine_path 反查自洽；
    # 跨天换件后需重启 GUI 刷新（已知边界，留证）。
    path = entry.get("path") or ""
    if path and not os.path.exists(path):
        return entry.get("label", "?") + " ｜ ⚠件已不存在" + suffix
    return entry.get("label", "?") + suffix


def registry_default_display(registry):
    for entry in registry:
        if entry.get("status") == "基线":
            return engine_display(entry)
    return engine_display(registry[0])
# P0 (2026-10-09): 本线模型换成 Coder390（旧值 Ternary-Bonsai-2-27B-ninfer-v3.ninfer 属前序 Bonsai 线，本线 models\ 不存在该文件）
# P1b (2026-10-09): 指向【自转 iq4_nl 版】。原件 MTP 头是 gguf_q4_0（引擎不支持，--spec mtp 必失败），
#   .mtp-iq4nl.ninfer 把该头转成 gguf_iq4_nl（与原件等长，全量 L1 通过），**裸解码与 MTP 两种模式都用它**。
#   实测定稿（同模型同 prompt，唯一变量 --spec mtp）：散文 decode 55.4→73.2 tok/s（接受率 22.6%）、
#   代码 184.3 tok/s（接受率 93.8%）；输出语义一致无劣化。
# 2026-10-30：无 vision 的 mtp-iq4nl 件已删除（实测「本件+--vision off」与「vision 件+--vision off」
#   显存完全相同 15,515 MiB、池上限完全相同）。默认改指 vision 件，不需要视觉时传 --vision off 即可。
MODEL       = os.path.join(ROOT, "models", "Qwen3.8-27B-Coder390-MTP+DFlash2.ninfer")   # 2026-11-07 dual-head

# ---------------------------------------------------------------
# 模型档（2026-10-10 用户裁决新增）
#   WHY: GUI 必须能切模型。否则"要用视觉就得换官方版"这条只能靠 bat 实现，
#        而实际上没人用 bat，全在启动器上选 —— 那样 vision 就是死功能。
#   ⚠ 以下为历史档位说明（iq4nl/iq4nlvis/q8mtp/orig 均已从下拉移除；当前只有 q2lynn/swift/gsq）：
#   iq4nl    : 自转 MTP 头（gguf_iq4_nl，239 MB）—— 历史定稿；**无 vision 组件**
#   iq4nlvis : ★iq4_nl 骨架 + 官方视觉塔（graft_vision.py 嫁接，2026-10-10 晚）
#              = 唯一"小 MTP 头 + 有视觉"的组合件；视觉塔 282 MiB，
#              整体比官方 Q8MTP 版小 202.5 MiB（差额正是 MTP 头 q8_0 -> iq4_nl）；
#              L1 全量 SHA-256：骨架 804 + 视觉 335 对象零不匹配
#              **实测（2026-10-10，TeleAgent）：40K 池 + 视觉并存成功**（free 898.4 MiB）、
#              **真实识图成功**；20K 亦成功（free 963.4 MiB）。代价：图片压 256 merged tokens、
#              CPU 编码 TTFT ~15.7s；**40K+视觉需干净 GPU**（有占用程序时缺 ~1 GB 起不来）
#   q8mtp    : 官方 Q8MTP 版（MTP 头 q8_0 = 451 MB，比 iq4nl 多 212 MB）—— 含 vision 组件；
#              选它时 GUI 会自动把 --kv-capacity 降到 20480（否则 40K 池起不来，实测过）
#   orig     : 原件（MTP 头是引擎不支持的 gguf_q4_0 -> 只能裸解码，做纯基线）
#   注：这里的 argv 列表留空 —— 模型是引擎的**位置参数**（第一个），不走 --flag。
# ---------------------------------------------------------------
# ── 模型档（2026-10-31 更正：显示名用模型技术名，不把量化名当自造品牌）──
#   q2lynn   = Coder390 · Q2LynnStyle 3.89bpw + 视觉塔（现役定稿，与 iq4nlvis 同文件）
#   iq4nl    = Coder390 · iq4_nl 头 · 无视觉（vision off 对照）
#   swift    = swift15_iq3s_mtp.ninfer（GSQ-RCO IQ3_S · 11.3 GiB 上卡 · 含视觉塔+MTP）
#              实测：载入 ~9s、方言 gguf_blocks_v1 可载；65,536@rk8v4 free 727.9 MiB、
#              65,536@nvfp4 free 1.09 GiB、57,344@int8 free 482.6 MiB（2026-11-14 复测 graph 64 可用；旧注「须 -Graph 192」作废）
#   iq4nlvis = Coder390 · iq4_nl + 视觉塔（嫁接件）
MODEL_OPTIONS = {
    "q2lynn":   ("★★Coder390 · 主Q2LynnStyle-3.89bpw · MTP-iq4_nl · 视觉bf16+gq · 12.3GiB", []),
    "swift":    ("Swift1.5 · 主IQ3_S-GSQ-RCO · MTP-iq3_s系混合 · 视觉bf16+gq · 11.3GiB（★默认模型）", []),
    # 2026-11-08：GSQ-RCO IQ3_S 转正。原版底座（无微调），MTP 与主权重同源，
    # 实测池与速度均优于/持平两个微调件，见 MODEL_BUNDLES 的 note。
    "gsq":      ("★★GSQ-RCO IQ3_S · 原版底座 · 池124K/88K · DF2 183.7 · MTP 141.6（512-token 口径）", []),
    # 2026-10-31：iq4nlvis 已删——与 q2lynn/iq4nl 同文件，DEFAULTS vision=off 让它实际"关视觉"，
    # 名字叫视觉塔却名不副实、且与 iq4nl 完全重复。视觉=q2lynn 已覆盖，无视觉=iq4nl 已覆盖。
    # 2026-10-31 用户令：BONSAI（件未下载）与 q8mtp（三项全负、池上限 50,000）已从下拉移除；
    # "orig" 已于 2026-10-30 删除（MTP 头是不支持的 gguf_q4_0）。下拉只留四个可起、有意义的档。
}
MODEL_PATHS = {

    # 2026-11-07: q2lynn 改用双头件（MTP + DFlash2 同一文件，靠 --spec 选头）
    #   --spec mtp     -> weights 12.3 GiB / pool 86,016 READY（与单 MTP 件零差别）
    #   --spec dflash2 -> weights 13.5 GiB / pool 40,960 READY（DFlash2 头多占 1.2 GiB）
    "q2lynn": os.path.join(
        ROOT, "models",
        "Qwen3.8-27B-Coder390-MTP+DFlash2.ninfer"),
    "swift":  os.path.join(ROOT, "models", "swift15_iq3s_mtp+dflash2.ninfer"),   # 2026-11-07 dual-head
    # 2026-11-08：GSQ-RCO IQ3_S 双头件。MTP 与主权重同源（同一 GGUF 的 blk.64.*，转换即带），
    # DFlash2 头由 graft_dflash2.py 追加。转换 59.9s，零补丁零嫁接。
    "gsq":    os.path.join(ROOT, "models", "gsq_iq3s_dual.ninfer"),

}
# --model-id 按档映射（2026-10-19 用户撞见 BUG：选 SWIFT1.5 但 model-id 仍是 coder390——
#   原 L765 硬编码 qwen3.8-27b-coder390，模型文件选对但标识没跟档走，误导性极强）：
#   swift = 日志实证名（"engine ready | swift-1.5-qwen3.8-27b-gsq-rco-iq3s"，2026-10-19 20:47）；
#   Coder390 系（q2lynn/iq4nl/iq4nlvis/orig）共用 coder390（同骨架同命名域，原值正确）；
#   bonsai = 件未下载的按文件名合理默认——起服后以 engine ready 行校正（预登记，勿当实证）。
# model-id 单一真源：仓库根 model_ids.json（2026-11-14 统一）
#   此前本文件与 scripts/engine_ctl.ps1 各写一份，同一模型两个 id；
#   另 bench.py / parlast.py 又写了第三个 swift-1.5-iq3_xxs。现全部以本文件为准。
_ids_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_ids.json")
try:
    with io.open(_ids_path, encoding="utf-8") as _f:
        _IDS = json.load(_f)
except Exception as _e:
    raise SystemExit("model_ids.json 缺失或损坏: %s (%r)" % (_ids_path, _e))
MODEL_IDS = {
    "swift":    _IDS["swift"],
    "q2lynn":   _IDS["q2lynn"],
    "gsq":      _IDS["gsq"],
}
# 含 vision 组件的模型档 —— validate() 用它做「模型 ↔ 视觉」配对校验。
# （q8mtp 已随模型文件移除，2026-10-11：iq4nlvis 全面取代。）
# 2026-11-08：gsq 件 components = text/vision/mtp/dflash2，视觉塔 282 MiB，实测 overlay 可起
VISION_CAPABLE_MODELS = frozenset(("q2lynn", "swift", "gsq"))  # 三件均含视觉塔；iq4nlvis 已删
# 模型 -> 池上限的强制联动表（_apply_model_coupling 用）。q8mtp 移除后暂空；将来按实测加。
MODEL_KVCAP_MAX = {
    # 2026-11-14 注（A6）：本表已降级为「通道判定不出时」的兜底。
    #   强制降池（_apply_model_coupling）已改为按通道查 MODEL_KVCAP_MAX_IGPU / _DGPU，
    #   与 validate() 的告警同源；本表少键不再导致某档裸奔。
    #   保留仅为向后兼容与人类查阅。
    # 2026-10-30 实测（sym3 / rk8v4 / 单并发 / fresh 起服，构建史 §184）
    # 2026-11-07 measured (live build + arith, iGPU, graph64, iq4nl MTP head 12.64 GiB):
    #   86,016 READY (runtime 2.98 GiB / slack 63.5) / 90,112 FATAL (need 3161.5 > avail 3116.7)
    #   => arith ceiling 86,016; old 58,368 was non-arith / dGPU-path, historical only
    "q2lynn": 86016,
    # 2026-11-06 实测（SWIFT-1.5 MTP + rk8v4 + graph192 + vision overlay，件 11.91 GiB）：
    #   90,112 free 277MiB / 92,160 223MiB / 94,208 169MiB / 95,232 141MiB 全 READY
    #   96,256 FATAL(need 3452>3433) / 98,304 FATAL / 102,400 FATAL
    #   ⇒ graph192 上限 = 95,232（早期 98,304 是 graph64 口径，已作废）
    # 2026-11-07 实测（build-1208b，核显通道，graph64）：
    #   无 arith：96K READY(free 61MiB)；100K FATAL(need 3487 > avail 3430)
    #   开 arith：100K/104K/108K/112K/116K/120K/124K 全 READY；128K FATAL
    #   ⇒ 天花板 126,976（全卡仅剩 14MiB、cudaMemGetInfo free=0，刀尖档）
    # 本值用于「超限告警」；两种口径取宽者，实际能否起看 arith 开关与当次余量。
    "swift": 126976,
    # 2026-11-27 全量精校：补齐双头档的兜底上限（实际强制降池仍走 IGPU/DGPU 两张表）
    "swift_dflash2": 90112,
    "q2lynn_dflash2": 40960,
    "gsq": 126976,
    "gsq_dflash2": 90112,
}

# ── 显示通道（2026-11-07 用户令：独显 / 核显通道切换开关）────────────────────
#   显示输出走哪条路，决定 5080 上有没有 ~1.1 GiB 被桌面吃掉。引擎改不了它，只能检测 + 限制。
#   igpu = 显示器接核显 → 桌面/浏览器/Overlay 全在核显 → 5080 used ~55-70 MiB（推荐）
#   dgpu = 显示器接独显 → 桌面占 5080 ~1.0-1.5 GiB → 池只能开小
#   实测（同一件同一参数，只换通道）：65,536 池的引擎内 free = 927.0 MiB(iGPU) vs 640.5 MiB(dGPU)；
#   102,400 无 arith 的 available = 3,599,761,408(iGPU) vs 3,335,987,200(dGPU)。
#   ⚠ arith 口径下纸面预算与通道无关（total − 权重 − 512MiB 恒定），
#     所以 dGPU 通道 + arith = 纸面够、真实供给少 ~1.1 GiB ⇒ 超卖更狠，风险更高。
CHANNEL_OPTIONS = {
    "auto": ("auto（自动检测当前通道·★默认·推荐）", []),
    "igpu": ("核显通道（显示器接核显 · 5080 全给引擎 · 推荐）", []),
    "dgpu": ("独显通道（显示器接独显 · 桌面占 ~1.1G）", []),
}
# 独显通道下的实测上限（均为 dGPU 口径；arith 下的 dGPU 尚未实测，取保守值）
MODEL_KVCAP_MAX_DGPU = {
    "q2lynn": 58368,        # 2026-10-30 dGPU 实测
    "q2lynn_dflash2": 32768,  # dGPU + DFlash2 unmeasured; conservative
    "swift": 98304,         # 2026-11-06 dGPU + graph64 实测
    "swift_dflash2": 51200,  # 2026-11-06 dGPU 实测（贴边 free 191 MiB）
    # 2026-11-08 dGPU 实测（桌面占 1,157 MiB / graph64 / arith / 单实例，物理余量取自 nvidia-smi）：
    #   gsq MTP  65,536 -> 143.1 tok/s（余 288 MiB）  ← 甜点
    #            81,920 -> 134.0 tok/s（余 105 MiB）  ← 余量已危险，速度反降
    #           126,976 ->  87.3 tok/s（余 0 B）      ← 桌面合成器被挤，会卡整机
    #   gsq DF2  40,960 -> 172.5 tok/s（余 144 MiB）  ← 甜点；90,112 会打到物理 0 B
    # 注意：dGPU 的物理余量比引擎纸面 free 少约 400 MiB，判上限一律以 nvidia-smi 为准。
    "gsq": 65536,            # dGPU 甜点 65,536；再往上转页出，速度反降
    "gsq_dflash2": 40960,    # dGPU 甜点 40,960
}
# 核显通道下的实测上限（2026-11-07，现役件 + arith）
MODEL_KVCAP_MAX_IGPU = {
    "q2lynn": 86016,
    "q2lynn_dflash2": 40960,  # DFlash2 head of the dual artifact (READY slack 32.8; 51,200 FATAL)
    "swift": 126976,
    "swift_dflash2": 90112,  # DFlash2 head, graph64 (90,112 READY slack 13.6 / 94,208 FATAL)
    "gsq": 126976,           # 2026-11-08 核显实测（slack 80.1；131,072 FATAL gap 29.6 MiB）
    "gsq_dflash2": 90112,    # 2026-11-08 核显实测（slack 13.6；94,208 FATAL）
}

# ── 每模型一套参数（2026-10-14 用户令）：换模型 → 自动切整套（KV/池/Graph/视觉）──
#   方法与判据（守望者/逐字门/bisect/gpu_probe/窗口 SOP）跨模型通用，一套定稿；
#   参数与基准每模型一套：Q2LYNN 集=冻结（baselines/q2lynn），SWIFT 集=现行（baselines/swift15_iq3s）。
MODEL_BUNDLES = {
    # 2026-11-08 GSQ-RCO IQ3_S（原版底座）：MTP 头与主权重同源，接受率 64.3%（四件最高）
    "gsq": {"kv": "rk8v4", "kvcap": "120k", "graph": "64", "vision": "overlay",
            "arith": "on",
            "note": "核显实测：MTP 126,976 READY（slack 80.1）/ 131,072 FATAL"
                    "（need 4245.3 > avail 4217.1）；**512-token prompt 同口径**（4 类负载 × 3 次，"
                    "唯一 user 保证 cache=0）：struct 141.6 / prose 125.5 / conv 110.2 tok/s"
                    "（接受率 61 / 50 / 41%）。旧 66-token 单题报的 152.7 与其他件口径不同，不可直接横比。"},
    # GSQ 的 DFlash2 头：weights 12.3 GiB（比 MTP 多 1.0），池随之降到 88k
    # 2026-11-14：池由 88k(90,112, slack 13.6 MiB) 降到 80k(81,920, slack 217.6 MiB)，
    #   与预设标签「③ GSQ · DFlash2 d5（80k）」及同头的 swift_dflash2 一致；要顶上限请在维度区手选 88k。
    "gsq_dflash2": {"kv": "rk8v4", "kvcap": "80k", "graph": "64", "vision": "overlay",
                    "arith": "on",
                    "note": "核显实测：90,112 READY（slack 13.6）/ 94,208 FATAL"
                            "（need 3222.1 > avail 3133.9）；**512-token 同口径**：struct 183.7 / "
                            "prose 137.7 / conv 131.5 tok/s（接受率 57 / — / 38%）。"
                            "注意：SWIFT DF2 同池 90,112 的 struct 是 196.7，本档并非最快；"
                            "旧 66-token 单题的 202.6 不可横比。"},
    "q2lynn": {"kv": "rk8v4",    "kvcap": "84k",   "graph": "64",  "vision": "overlay",
               "arith": "on",   # 86,016 的实测口径即 arith=on；无 arith 时上限止步 96,304
               "note": "冻结基准（不再作为默认主力）；2026-11-07 现行口径：arith=on 上限 86,016（实测 READY slack 63.5；90,112 FATAL）；无 arith 的旧上限 58,368（2026-10-30 独显口径）仅作历史参考"},
    "swift":  {"kv": "rk8v4",    "kvcap": "115.2k", "graph": "64",  "vision": "overlay",
               "arith": "on",   # 124k 必须 arith：100k 无 arith 实测即 FATAL（3486.6 > 3433）
               "note": "核显实测：126,976 READY，graph 64 可用（旧注『必须 192』2026-11-14 复测作废）；"
                       "512-token 同口径：struct 161.4（接受率 73%，MTP 头最高；同池 DFlash2 d5=196.7 更快）/ prose 121.6 / conv 118.2 tok/s；"
                       "int8 档池取 57,344–61,440"},
    # swift_dflash2 非 GUI 模型档，由 spec=d* 联动套用（2026-11-04 §203）：
    # 2026-11-06 修 BUG：kvcap 必须是 KVCAP_OPTIONS 的**键**（"16k"），不是 token 数。
    # 原写 "16384" 不在键集内 ⇒ 套档循环 _val not in _table 直接 continue，
    # DFlash2 仍带 MTP 的 64k 池起服 ⇒ FATAL（2764170240 > 2458910720）。
    # q2lynn_dflash2：CODER390 双头件的 DFlash2 头，由 spec=d* 联动套用（2026-11-08）。
    # 实测（现役件 + arith，核显通道，graph64，双头件 14.02 GiB）：
    #   40,960 READY（runtime 1.85 GiB / slack 32.8 MiB）/ 51,200 FATAL
    # DFlash2 头比 MTP 头多占 1.2 GiB（drafter 的 q/k/v 走 BF16），故池必须降到 40K。
    "q2lynn_dflash2": {"kv": "rk8v4", "kvcap": "40960", "graph": "64", "vision": "overlay",
                       "arith": "on",
                       "note": "CODER390 DFlash2 头（双头件同文件，--spec dflash2）；"
                               "实测上限 40,960（READY slack 32.8 / 51,200 FATAL）；"
                               "512-token 同口径：struct 140.6 / prose 94.7 / conv 102.0 tok/s"
                               "（六臂最低，主因是权重 14.02 GiB 换来池只有别件 45%，不是头质量差）"},
    "swift_dflash2": {"kv": "rk8v4", "kvcap": "80k", "graph": "64", "vision": "overlay",
                      "arith": "on",
    # 2026-11-07 measured (live build + arith, iGPU path, graph192, DFlash2 13.29 GiB):
    #   81,920 READY (runtime 2.97 GiB / slack 89.6) / 86,016 FATAL (need 3146.7 > avail 3133.9)
    #   => arith ceiling 81,920; the 11-06 51200/65536 rows below are non-arith, historical only
                      # 2026-11-06 三段实测更正（旧注「rk8v4 池上限 20480」已过时）：
                     #   16384 -> 稳（§205 夜班全档，甜品 d4/d5 121-124 tok/s，k0 基线 66）
                     #   51200 -> 能起，free 仅 191.0 MiB（logs\serve_20261106_075112.log）
                     #   65536 -> FATAL（runtime 需 2.57 GiB > 剩 2.29 GiB，074534/074603）
                     # 2026-11-14 复测（核显 + arith + graph64 + 512-token 口径）：
                     #   90,112 READY (slack 13.6) / 94,208 FATAL；连续 5 个真实请求全成功
                     #   => 上面 L334-340 的「81,920 READY / 65,536 FATAL」「甜品 121-124」全是
                     #      独显 + 非 arith 时代的旧口径，已作废（当时权重/配置均不同）
                     "note": "核显实测 2026-11-14：90,112 READY（94,208 FATAL），graph64 + arith；"
                              "**512-token 同口径**：struct 196.7（**六臂最快**）/ prose 142.7 / "
                              "conv 129.1 tok/s（接受率 53% / 41%）。"
                              "旧注「甜品 d4/d5=121-124、65536 即 FATAL」为独显+16k 池旧口径，已作废。"},
}
# SWIFT 按投机类型切的模型件（2026-11-04 用户令：DFlash 与 MTP 互斥 = 换件实现）：
SWIFT_DFLASH2_MODEL = os.path.join(ROOT, "models", "swift15_iq3s_mtp+dflash2.ninfer")   # 2026-11-07: dual-head, DFlash2 head lives in the same file
CONFIG_FILE = os.path.join(ROOT, "ninfer_launcher_profiles.json")
LOG_DIR = os.path.join(ROOT, "logs")
TEE_SCRIPT = os.path.join(ROOT, "serve_tee.py")
PORT_DEFAULT = 8094
# tee 需要“带控制台”的 python.exe（GUI 以 pythonw 运行，用它起 tee 会得空白窗口）
PYTHON_EXE = sys.executable.replace("pythonw.exe", "python.exe").replace("pythonw", "python")

# 池 token 数（= config 里的 --kv-capacity）。池外部分由 KVMem 环下沉 host，不是"prompt+输出必须 ≤ 池"：
#   生产档 115,200（1,800 页）+ 引擎 overpool 230,400 ⇒ 224,874 token prompt 实测完成（12/12 针全过，
#   构建史 §273 / work/data/20261209_kvprobe/csd224）。超过 overpool 才会失败或丢中段；
#   引擎对 prompt>pool 每 30s 打一条 warning，明示"答案需按未验证对待"。
# ⚠️ 旧口径（2026-10-10，growth 时代）"超池必截断/worker 崩"已作废：growth 判死并移除；
#    现行安全阀是 hemostat=on + host-backed/overpool。--default-max-tokens 仍只是服务端默认上限。
# P1b (2026-10-09) 定稿值 = 40960；★2026-10-11 00:11 池上限标定（growth OFF）：65,536 缺 378 MiB、
#   57,344 差 17.3 MiB（临界）、55,296（864 页）当晚成功（free 534.4 MiB），
#   55K + 视觉（iq4nlvis + --vision-cpu）同样成功（free 490.4 MiB）。
# ★ 用户裁决（2026-10-11）：定稿 = **51200（800 页）**——55,296 为贴边上限，次日桌面负载 +25 MiB
#   即拒启（缺 23.6 MiB，`55k_underload_failed.log`），不可复现；51200 对其释放 55.6 MiB，日常稳定。
#   池扩容极便宜（rk2v4-e8 下 ≈0.83 MB/页）。起服必须带 KV_ENV 六开关（缺 NINFER_KV_WINDOW 直接拒启）。
#   ⚠️ 池 < 逻辑上下文（--max-context 262144）是**设计如此**：池外的页由 KVMem 环下沉到 host
#   （--host-kv-mib 16384）；实测 20,203 tokens prompt 检索答案正确（ring retrieve restored=128）。
# 2026-11-08: 原为硬编码 51200（旧定稿池），会在 maxout 校验里误报"超过池"。
# 改为按当前选中的 kvcap 档实时取值；解析不出时回退生产默认 115,200。
KV_POOL_TOKENS_FALLBACK = 115200


# KVMem 六开关：缺一 = 起得来但静默答错（缓存命中率高、中段答错、零报错）。GUI 内固定注入。
# ⚠️ NINFER_KV_WINDOW 同时是"允许 --kv-capacity < --max-context"的开关（serve_options.cpp:1124-1132）：
#    不设它，引擎强制要求 kv-capacity ≥ max-context 并拒绝启动（--kv-capacity must be at least --max-context）。
# ★ NINFER_KV_SINK（2026-10-11 官方 D-01 对标，docs/13）：attention-sink 骨架页（demotion 唯一不碰的区域，
#    context.cpp:1946/2033）。引擎默认 4 页=256 token ⇒ 老页毫无保护，多轮 replay 逐轮挤出早期上下文
#    （页漂移，122K 会话 hidden 931 页）。官方实测 sink 0→10240 把"深层埋针取回" 221.66s => 1.4s；
#    官方 agent 表面实测需求 2,808 token=44 页（context.cpp:2466 注释）。取 5120（80 页，RC2 同款默认）。
# 2026-11-14 修：以下三项经 7 次实测（evidence/repro/kv_window_matrix_28k_80k.md）确认有误
#   WINDOW 32768 → 工作窗口只有 512 块；RETRIEVE 8192 → 52K prompt prefill 只剩 141；
#   SCORE_BUDGET 此前根本没注入，引擎自带 32768 默认，同样锁在 512 块。
#   现在 WINDOW 由 kvwindow 维度覆盖，SCORE_BUDGET 恒 ≥ 262144，RETRIEVE 由 retrieve 维度决定（当前默认 34,560）。
#   2026-12-11（路线2 生产档 + RET 转正）：默认 = 115.2k 池 / 122,880 窗口 / 34,560 检索（= PRESET ②）；
#   2026-11-27 的 120,000 保留为「120k」档（池更小时压力区封顶更早）。
KV_ENV = {
    "NINFER_KV_WINDOW":          "122880",    # 生产默认（115.2k 池 / 122,880 窗口）；GUI 由 kvwindow 维度覆盖
    "NINFER_KV_SINK":            "14400",   # 2026-12-19：对齐 12-17/18 生产姿态（原 5120）
    # 本表的值只在"不经 GUI 的直载路径"生效——GUI 路径由 env_for_launch 的维度覆盖，
    #   默认档见 DEFAULTS["kvwindow"] / DEFAULTS["retrieve"]。
    #   池 1,800 页前提下：非压力份额 = 1,800×60% = 1,080 页；压力区 = 1,800−80 = 1,720 页；
    #   检索 34,560（540 页/轮，2026-12-11 转正）实际受这两道封顶；旧 122,880（1,920 块名义值）保留为对照档。
    "NINFER_KV_RETRIEVE":        "34560",    # 2026-12-11 转正：540 页/轮（五臂召回+三点 rows 实测背书）；GUI 维度仍可覆盖
    # 刀5 懒打分的池页数（直载路径也要给对；GUI 路径由 env_for_launch 按当前池覆盖）。
    "NINFER_C7_LAZY_POOL_BLOCKS": "1800",
    # 生产档 ② 另显式写 OVERPOOL_TOKENS=230400；引擎默认即 230400（2026-12-09 L3/csd224
    #   日志 `overpool_tokens=230400`），故默认路径不写等价。CONSUME_OFF/SKIP_SYNC 空 = 不设。
    "NINFER_TERNARY_KVMEM_SCORE_BUDGET": "262144",   # 2026-12-19：对齐 R1/R2 值（原 131072；引擎默认 32768 → 512 块）
    "NINFER_TERNARY_KVMEM_OVERPOOL_TOKENS": "230400",   # 2026-12-19：对齐 R1/R2 值（显式写入；引擎默认亦 230400）
    "NINFER_KV_RING":            "1",   # 已空转（B30 后源码零 getenv）；保留仅作历史兼容
    "NINFER_HOST_PAGEABLE":      "1",
    "NINFER_KV_REUSE_HOSTBACKED": "1",
    # 2026-11-22 刀5：无压力期跳过打分（池页数由 env_for_launch 按当前池动态注入；
    #   漏配池页数 ⇒ 引擎内 fail-closed 退回旧版行为，仅变慢不会出错）
    "NINFER_C7_LAZY_SCORE":      "1",
    # 2026-11-24 快路开关（显式化；默认 "1" = 开，与之前行为逐字相同，KV_ENV 原本不设此变量）。
    #   改 "0" ⇒ 关内容打分、回退词面排序：实测 135K 超池 77.3s vs 201.6s、三问答案逐字相同；
    #   但语义检索能力未验（"query 与目标页无共同词"的形态），切 "0" 前必须真实负载 A/B。
    #   改此值即全量生效，属交付面变更，需审批包。
    "NINFER_TERNARY_KVMEM_SCORE": "1",
    # 2026-12-26 D 修复转正（DDBBB3E8）：打分扫描范围=请求自身已写块 N_self（验收臂 REQUEST_SCOPE=1：
    #   段1 C156 等价 / 段2 target1 492.172s vs 907.93s / 段3 needle 两臂 6/6）；引擎默认 0=旧路径。
    "NINFER_KV_SCORE_REQUEST_SCOPE": "1",
    # 2026-11-25 刀6 退役：压力区恒等必打（引擎侧已写死，env 对压力区失效）。
    #   依据：深超池 45% 时 PERIOD=8 丢中段针（3/3 复现），PERIOD=1 三针全对（3/3）；
    #   代价仅 +6.85s/120K 预填。非压力区仍按 8-chunk 周期跳过（刀5 保留）。
    #   此 env 保留仅为兼容旧版启动脚本，引擎新件不再读取。
}

# KV 工作窗口（2026-11-14 新增维度）：决定 ring 环一次能容纳多少 token 而不换页，
#   同时是"允许 --kv-capacity < --max-context"的开关。auto = 跟随当前 KV 池容量。
#   32k 保留作回退/对照（42K prompt 起就会丢块）。env 由 _kvwindow_env() 展开三件套。
KVWINDOW_OPTIONS = {
    "auto":  ("窗口：自动 = 池容量（备选 · 换池档时跟随）", []),
    "32k":   ("窗口：32,768（旧默认 · 42K 起丢块 · 仅对照）", []),
    "64k":   ("窗口：65,536", []),
    "80k":   ("窗口：81,920（= 80k 池上限）", []),
    "128k":  ("窗口：131,072（需 ≥120k 池）", []),
    "120k":  ("窗口：122,880（★默认生产 · 路线2 / S2 台账）", []),
}
# 真源：窗口档 -> token（_kvwindow_env 与池帽豁免共用；禁止再写第二份字典——TELE 2026-11-18 条件①）
KVWINDOW_TOKENS = {"32k": 32768, "64k": 65536, "80k": 81920, "128k": 131072, "120k": 122880}

# KV 检索量（2026-11-14 新增维度，NINFER_KV_RETRIEVE）。
#   语义：**每个 prefill chunk** 从 host 侧 KV 恢复多少块到 device（不是总量）。
#   块 = 64 token，故 32768 → 512 块/轮，日志体现为 `ring retrieve ... restored=512`。
#   取舍：调大 ⇒ 每轮搬得多、轮数少；调小 ⇒ 每轮搬得少、轮数多。
#   2026-11-27 同件同语料对照：64k vs 120k 的冷池/池满二次差仅 Δ0.6/0.5 s；
#   2026-12-09 路线2 生产档把默认升到 122,880（1,920 块名义值，实际受池份额封顶）。
RETRIEVE_OPTIONS = {
    "auto": ("检索量：自动 = 跟随窗口（win/2，下限 8,192，上限 65,536）", []),
    "8k":   ("检索量：8,192（128 块/轮 · 保守）", []),
    "32k":  ("检索量：32,768（512 块/轮）", []),
    "34.5k": ("检索量：34,560（540 块/轮 · ★2026-12-11 实测背书 · 默认生产）", []),
    "64k":  ("检索量：65,536（1,024 块/轮 · 超池增量 prefill 提速）", []),
    "120k": ("检索量：120,000（名义 1,875 块/轮 · 旧乙案档）", []),
    "122880": ("检索量：122,880（1,920 块/轮 · 旧生产档/对照）", []),
}


# 私有续接目录容量（2026-11-14 加维度，argv 旗标 --max-private-continuations）。
#   语义：最多同时"记住"多少条**独立对话链**的 KV 状态，供下次续写命中复用。
#   CLI 原文：`--max-private-continuations N  private continuation catalog (default 2x max-concurrency)`。
#   槽位状态：Free / ReservedMaterialization / Active / **Catalogued**。
#   ⚠ Catalogued = 旧对话被"编目留档"、占着块却不干活 —— 压缩后 ring 废块的来源。
#   默认 1 的取舍：只记 1 条链，新会话进来旧链必须让位 ⇒ 废块立即释放；
#     代价是同会话并行分支（subagent / 双窗口）切回去要重新 prefill。
#   与异步页流水（NINFER_ASYNC_DEMOTE_DEPTH）无关：那个是"同时搬几批页"。
PRIVCONT_OPTIONS = {
    "1": ("私有续接 1（★默认 · 只记 1 条对话链 · 废块立即让位）",
          ["--max-private-continuations", "1"]),
    "2": ("私有续接 2（引擎默认 = 2×并发 · 旧链留档不释放）",
          ["--max-private-continuations", "2"]),
    "4": ("私有续接 4（多路并行 / subagent 同时跑时用）",
          ["--max-private-continuations", "4"]),
}

# 异步页流水主开关（2026-10-17 用户要求：AB 测试直接入口）。
#   NINFER_ASYNC_DEMOTE = 1 异步（引擎默认，本线核心改进）；= 0 同步批回退（OFF 对照臂）。
#   实测依据（同 exe 单变量对照）：docs\实验-超池异步ONOFF对照-20261016（r=OFF/ON=1.13，单发打平）；
#   docs\实验-深轮重载ONOFF对照-20261016（r=0.801<0.85，深载净收益成立；最深段 ≈2×、ring STALL 33→2）。
#   ⚠️ 这是"环境变量"维度（不是 argv）：GUI 选 OFF 注入 NINFER_ASYNC_DEMOTE=0，选 ON 显式写 1（自证无歧义）。
ASYNC_OPTIONS = {
    "on":  ("异步页流水：开（默认 · 本线核心改进）", {"NINFER_ASYNC_DEMOTE": "1"}),
    "off": ("异步页流水：关（同步回退 · A/B 对照臂）", {"NINFER_ASYNC_DEMOTE": "0"}),
}

# 异步页流水深度（2026-10-19 用户令增加：A/B 开关之外，可选"几批在飞"）：
#   NINFER_ASYNC_DEMOTE_DEPTH = 同时 in-flight 的 demote 批数（搬运与计算的重叠深度）。
#   依据：docs\工程史挂账46 v2.1（深度=2 实测 10+ 轮零降速）；2026-10-19 浅载三档对照
#   （D2 avg 187.1 > D0 183.6 > D1 182.6：2 批在飞最优、1 批反而最差、深载收益待测）。
#   ⚠ 深载分档（1/3/4 批）尚未实测——调度要保守保守再保守，默认 2。
ASYNC_DEPTH_OPTIONS = {
    "1": ("1 批在飞（浅载实测最差档 · 谨慎选）", {"NINFER_ASYNC_DEMOTE_DEPTH": "1"}),
    "2": ("2 批在飞 · 默认（净收益成立）", {"NINFER_ASYNC_DEMOTE_DEPTH": "2"}),
    "3": ("3 批在飞（深载未实测 · 保守）", {"NINFER_ASYNC_DEMOTE_DEPTH": "3"}),
    "4": ("4 批在飞（深载未实测 · 保守）", {"NINFER_ASYNC_DEMOTE_DEPTH": "4"}),
}

# ---------------------------------------------------------------
# 维度定义：key -> {value: (显示名, 附加参数列表)}
# ---------------------------------------------------------------
# 投机解码：键 -> (显示名, 参数)。k0=无, k1..k15=MTP, d1..d15=DFlash2
# 对齐旧项目写法：MTP 与 DFlash2 都提供完整 K 值 1..N，不写死单一档。
SPEC_OPTIONS = {"k0": ("无（裸档 · 慢 · A/B 对照用）", [])}
SPEC_OPTIONS.update({f"k{i}": (f"MTP K={i}" + ("（★MTP 甜点 · 大池）" if i == 3 else ""),
                               ["--spec", "mtp", "--draft-tokens", str(i)])
                     for i in range(1, 16)})   # 2026-10-31 用户令：K 档由 1..5 扩到 1..15（引擎上限 15）
def _dlabel(i):
    if i == 5:
        return "DFlash2 K=5（★六臂 struct 196.7 · 甜点）"
    if i == 4:
        return "DFlash2 K=4（190.7 · 接受率 69.8% 最高）"
    return f"DFlash2 K={i}"


SPEC_OPTIONS.update({f"d{i}": (_dlabel(i),
                               ["--spec", "dflash2", "--draft-tokens", str(i)])
                     for i in range(1, 16)})
# 2026-11-04：DFlash2（d1..d15）恢复——SWIFT DFlash2 件已建成（swift15_dflash2.ninfer，§203），
# 起服实测 17.3%/19.9% 接受率、decode 87-93 tok/s。仅 SWIFT 模型可用（联动见 _apply_model_coupling d）；
# 选 d* 自动切 DFlash2 件与参数集，选 MTP/无 切回 MTP 件——两件互斥由件切换实现。
# 投机自适应（2026-10-31 用户令接入）：引擎 --adaptive-mtp，每轮在 3..--draft-tokens 间
# 按 drafts 实测存活率 + 轮成本自动选宽度；仅 --spec mtp 有效（k0/dflash2 加会被引擎拒启）。
ADAPTIVE_MTP_OPTIONS = {
    "off": ("关 · 固定 K（--draft-tokens K 恒定）（★默认）", []),
    "on":  ("开 · 投机自适应（--adaptive-mtp，每轮 3..K 自适应）", ["--adaptive-mtp"]),
}
KV_OPTIONS = {
    "k8v4":     ("k8v4（官方默认）", ["--kv-dtype", "k8v4"]),
    "rk8v4":    ("rk8v4（★本线定稿 · 8bit key + 4bit value）", ["--kv-dtype", "rk8v4"]),
    "rk4v4":    ("rk4v4",           ["--kv-dtype", "rk4v4"]),
    "rk4v4-e8": ("rk4v4-e8",        ["--kv-dtype", "rk4v4-e8"]),
    "rk2v4-e8": ("rk2v4-e8（最省显存 · 2bit key · 精度最低；旧「定稿」说法已过时）", ["--kv-dtype", "rk2v4-e8"]),
    "nvfp4":    ("nvfp4",           ["--kv-dtype", "nvfp4"]),
    "fp8":      ("fp8",             ["--kv-dtype", "fp8"]),
    "int8":     ("int8",            ["--kv-dtype", "int8"]),
    "bf16":     ("bf16",            ["--kv-dtype", "bf16"]),
}
# GDN 循环状态存储精度（2026-10-20 挂账 #37/#47 过门实验后接入启动器）：
#   引擎 CLI 旗标 --gdn-state-fp16：recurrent state 以 FP16 存储（recurrence 仍 FP32 计算，
#   仅轮间存储取整）。三件（sym3 生产 / offi 判决 / S13 历史受控件）二进制均实证支持该旗标。
#   实验结论（构建史 §145）：host state pinned 1.15 GiB→598.6 MiB（减半确证）；
#   agent 红线提示（代码/JSON/逐字复述/shell）5/5 逐字全过、reasoning 8/8 全等；
#   开放式解释 prompt 6/8 条件档（p6/p7 各一处同义 paraphrase）。
#   ★预登记判据为 >=7/8 过、5-6/8 条件——用户裁定"agent 域全过即可接受"后按条件档接入，
#     生产预设默认开；压力预设（谷实验臂）显式关=实验连续性（历史谷数据均为 FP32 配置）。
#   老用户组合（profiles json 旧键）加载时走 fallback "off" ⇒ 不静默改历史组合配置。
FP16STATE_OPTIONS = {
    "off": ("关 · FP32 状态（★默认 · 逐字可复现）", []),
    "on":  ("开 · FP16 状态（host state 减半 · 按需开启）", ["--gdn-state-fp16"]),
}
CTX_OPTIONS = {
    "32k":  ("32K",   ["--max-context", "32768"]),
    "64k":  ("64K",   ["--max-context", "65536"]),
    # 2026-11-14 补：与六档池容量对齐，用户才能把上下文设进池内（否则必然超池走 host 往返）
    "80k":  ("80K（对齐 DFlash2 80k 池）", ["--max-context", "81920"]),
    "120k": ("120K（对齐 MTP 120k 池）",   ["--max-context", "122880"]),
    "128k": ("128K",  ["--max-context", "131072"]),
    "150k": ("150K",  ["--max-context", "153600"]),
    "160k": ("160K",  ["--max-context", "163840"]),
    "170k": ("170K",  ["--max-context", "174080"]),
    "180k": ("180K",  ["--max-context", "184320"]),
    "200k": ("200K",  ["--max-context", "204800"]),
    "224k": ("224K",  ["--max-context", "229376"]),
    "256k": ("256K（★本线定稿 · 模型原生上限）", ["--max-context", "262144"]),
}
KVCAP_OPTIONS = {
    # ── 表述统一规则（2026-11-08 用户令）─────────────────────────────────
    #   格式：'<token> · <标注>'
    #   ★ = 某个模型某个投机头的实测量上限，格式 '★<模型>-<头> 上限'
    #       C390 = CODER390（q2lynn） / S15 = SWIFT15（swift）
    #       MTP  = MTP 头          / DF2 = DFlash2 头
    #   需 arith = 只有 arith=on 才能起（无 arith 的 available 约 3433 MiB）
    #   无 arith 可起 = arith 关也能起
    #   ⛔ = 超 126,976 天花板，保留作备用档，不可用
    "auto":   ("auto · 按剩余显存", ["--kv-capacity", "auto"]),
    "5376":   ("5,376 · 最小合法（84 页 · KV_SINK 锁）", ["--kv-capacity", "5376"]),
    "16k":    ("16,384 · 保守档", ["--kv-capacity", "16384"]),
    "17920":  ("17,920 · 官方默认", ["--kv-capacity", "17920"]),
    "20480":  ("20,480 · 20K 省显存", ["--kv-capacity", "20480"]),
    "32k":    ("32,768 · 中小池", ["--kv-capacity", "32768"]),
    "40960":  ("40,960 · ★C390-DF2 上限（slack 32.8 MiB；51,200 FATAL）", ["--kv-capacity", "40960"]),
    "49152":  ("49,152 · 48K", ["--kv-capacity", "49152"]),
    "50000":  ("50,000 · 历史档（原 q8mtp 上限，该模型已移除）", ["--kv-capacity", "50000"]),
    "51200":  ("51,200 · 旧定稿档", ["--kv-capacity", "51200"]),
    "55296":  ("55,296 · 贴边档（需净 GPU）", ["--kv-capacity", "55296"]),
    "58368":  ("58,368 · 历史档（原 iq4_nl 上限）", ["--kv-capacity", "58368"]),
    "64k":    ("65,536 · 无 arith 可起", ["--kv-capacity", "65536"]),
    "80k":    ("81,920 · DFlash2 速度基线（无 arith 可起）", ["--kv-capacity", "81920"]),
    "84k":    ("86,016 · ★C390-MTP 上限（slack 63.5 MiB；90,112 FATAL）", ["--kv-capacity", "86016"]),
    "88k":    ("90,112 · ★S15-DF2 上限（graph64 slack 13.6 MiB；94,208 FATAL）", ["--kv-capacity", "90112"]),
    "90k":    ("92,160 · 无 arith 可起", ["--kv-capacity", "92160"]),
    "92k":    ("94,208 · 无 arith 可起", ["--kv-capacity", "94208"]),
    "93k":    ("95,232 · 无 arith 可起", ["--kv-capacity", "95232"]),
    "94k":    ("96,256 · 无 arith（graph192 口径下 FATAL）", ["--kv-capacity", "96256"]),
    "96k":    ("98,304 · 无 arith 上限（free 61 MiB）", ["--kv-capacity", "98304"]),
    "100k":   ("102,400 · 需 arith", ["--kv-capacity", "102400"]),
    "104k":   ("106,496 · 需 arith", ["--kv-capacity", "106496"]),
    "108k":   ("110,592 · 需 arith · 超池答案unverified", ["--kv-capacity", "110592"]),
    "112k":   ("114,688 · 需 arith", ["--kv-capacity", "114688"]),
    "115.2k": ("115.2k · ★默认生产（1,800 页 · 224K 12/12；TTFT 221s / 总 232-235s）", ["--kv-capacity", "115200"]),
    "116k":   ("118,784 · 需 arith（全卡剩 16 MiB）", ["--kv-capacity", "118784"]),
    "120k":   ("122,880 · 需 arith（【口径 2026-11-07，未复测】全卡剩 36 MiB）", ["--kv-capacity", "122880"]),
    "124k":   ("126,976 · ★S15-MTP 上限（全卡剩 14 MiB · 刀尖）", ["--kv-capacity", "126976"]),
    "128k":   ("131,072 · ⛔FATAL（need 4245.3 > avail 4217.1）", ["--kv-capacity", "131072"]),
    "150k":   ("153,600 · ⛔超天花板 · 备用", ["--kv-capacity", "153600"]),
    "160k":   ("163,840 · ⛔超天花板 · 备用", ["--kv-capacity", "163840"]),
    "170k":   ("174,080 · ⛔超天花板 · 备用", ["--kv-capacity", "174080"]),
    "180k":   ("184,320 · ⛔超天花板 · 备用", ["--kv-capacity", "184320"]),
    "200k":   ("204,800 · ⛔超天花板 · 备用", ["--kv-capacity", "204800"]),
    "224k":   ("229,376 · ⛔超天花板 · 备用", ["--kv-capacity", "229376"]),
    "256k":   ("262,144 · ⛔超天花板 · 备用", ["--kv-capacity", "262144"]),
}
# ── 长前缀锚：按 KV 池推荐锚大小（2026-11-06 用户令）────────────────────────
# 依据：docs\03-归因与结论\调研-上游对照-Strata与KVMem-v0.19-...md
#       §14.4 门槛公式 / §14.5 池档表 / §14.13 公式法（三档余量）。
# ⚠ 诚实口径：256 页工作集来自 tancau 原型 capture.cpp:35-39 的推导，
#    本仓没有把它写成常量（容量走 startup.cpp 的 host-cache 预算）。
#    因此下面是**按报告公式的静态建议值，本仓未实测**，不是性能承诺。
# ⚠ 语义口径：本仓 --long-anchor-spacing 是「私有长锚之间的最小间距」，
#    不是 tancau 的 32K 绝对 grid 步长；这里把推荐锚大小映射到该旋钮，
#    属于近似控制，不能等同「引擎已按池自动选锚」。
ANCHOR_TOKENS_PER_PAGE = 64
ANCHOR_WORKSET_PAGES = 256
ANCHOR_RESERVE_PAGES = {"conservative": 200, "balanced": 64, "aggressive": 0}
ANCHOR_STRIDES = (8192, 16384, 32768, 65536, 131072)  # 2 的幂，与报告公式法一致
ANCHOR_SIZE_TOKENS = {"8k": 8192, "16k": 16384, "32k": 32768,
                      "64k": 65536, "128k": 131072}

ANCHOR_OPTIONS = {
    "off": ("关 · 不启用长锚（★默认，2026-12-11 起）", []),
    "on":  ("开 · 启用长前缀锚（opt-in）", []),
}
ANCHOR_SIZE_OPTIONS = {
    "auto": ("自动 · 按当前 KV 池推荐（★建议）", []),
    "8k":   ("8K（8192 tok / 128 页）",   ["--long-anchor-spacing", "8192"]),
    "16k":  ("16K（16384 tok / 256 页）", ["--long-anchor-spacing", "16384"]),
    "32k":  ("32K（32768 tok / 512 页）", ["--long-anchor-spacing", "32768"]),
    "64k":  ("64K（65536 tok / 1024 页）", ["--long-anchor-spacing", "65536"]),
    "128k": ("128K（131072 tok / 2048 页）", ["--long-anchor-spacing", "131072"]),
}


def kvcap_tokens_of(combo):
    """取当前 KV 池 token 数；auto / 未知值返回 None（起服后才有真实值）。"""
    _fallback = DEFAULTS["kvcap"]
    ent = KVCAP_OPTIONS.get(str(combo.get("kvcap", _fallback)), KVCAP_OPTIONS[_fallback])
    try:
        return int(ent[1][1])
    except (IndexError, TypeError, ValueError):
        return None


def kv_pool_tokens_of(combo):
    """当前选中档位的池 token 数（供 maxout 超池校验用）。"""
    tok = kvcap_tokens_of(combo)
    return int(tok) if tok else KV_POOL_TOKENS_FALLBACK


def anchor_advice(pool_tokens, policy="conservative"):
    """报告 §14.13 公式法：锚页数 + 256 页工作集 + 余量 ≤ 池页数，取最大 2 次幂。"""
    reserve = ANCHOR_RESERVE_PAGES.get(policy, ANCHOR_RESERVE_PAGES["conservative"])
    pages = int(pool_tokens) // ANCHOR_TOKENS_PER_PAGE
    budget = pages - ANCHOR_WORKSET_PAGES - reserve
    advice = 0
    for s in ANCHOR_STRIDES:
        if s // ANCHOR_TOKENS_PER_PAGE <= budget:
            advice = s
        else:
            break
    return {"pool_tokens": int(pool_tokens), "pages": pages, "reserve": reserve,
            "budget_pages": budget, "advice_tokens": advice,
            "advice_pages": advice // ANCHOR_TOKENS_PER_PAGE,
            "margin_pages": budget - advice // ANCHOR_TOKENS_PER_PAGE}


def anchor_effective_spacing(combo):
    """实际传给引擎的 --long-anchor-spacing 数值（auto 档按池算）。"""
    size = str(combo.get("anchorsize", "auto"))
    if size != "auto":
        return ANCHOR_SIZE_TOKENS.get(size, 8192)
    pool = kvcap_tokens_of(combo)
    if pool is None:
        return 8192  # auto 池无法预知 ⇒ 保守 8K，起服后以日志 capacity 行为准
    return anchor_advice(pool)["advice_tokens"] or 8192


def anchor_calc_lines(combo):
    """右侧信息区的计算提示（逐行显示，纯文本）。"""
    pool = kvcap_tokens_of(combo)
    on = combo.get("anchor", "off") == "on"
    size = str(combo.get("anchorsize", "auto"))
    label = "开（默认）" if on else "关（非默认）"
    size_label = ANCHOR_SIZE_OPTIONS.get(size, ANCHOR_SIZE_OPTIONS["auto"])[0]
    out = ["【长前缀锚】%s ｜ 大小：%s" % (label, size_label)]
    if pool is None:
        out.append("池 = auto：起服前算不出页数，建议改固定池档")
        out.append("或起服后看日志 `capacity | KV xx,xxx tokens` 行再选锚大小")
        out.append("auto 池 + 自动档 ⇒ 暂按保守 8K 下发（--long-anchor-spacing 8192）")
        return out
    cons = anchor_advice(pool, "conservative")
    bal = anchor_advice(pool, "balanced")
    agg = anchor_advice(pool, "aggressive")
    fmt = lambda t: ("%dK" % (t // 1024)) if t else "不锚"
    out.append("池 %d tok ÷ 64 = %d 页" % (pool, cons["pages"]))
    min_stride_pages = ANCHOR_STRIDES[0] // ANCHOR_TOKENS_PER_PAGE
    if cons["budget_pages"] < min_stride_pages:
        out.append("− 工作集 256 页 − decode 余量 %d 页（保守）⇒ 余量不足 %d 页（最小 8K 锚）"
                   % (cons["reserve"], min_stride_pages))
        out.append("⇒ 按报告 §14.13 门槛：该池无可用锚，建议关锚或调大 KV 池")
        if on:
            _fallback = anchor_effective_spacing(combo)
            _how = "自动档退到最小档" if size == "auto" else "手选档仍按所选值"
            out.append("⚠ %s下发 --long-anchor-spacing %d，仅供试跑；256 页工作集本仓未实测"
                       % (_how, _fallback))
        return out
    out.append("− 工作集 256 页 − decode 余量 %d 页（保守）= 可供锚 %d 页"
               % (cons["reserve"], cons["budget_pages"]))
    out.append("⇒ 推荐 %s（%d 页），门槛 %d+256=%d 页 ≤ %d 页，余 %d 页"
               % (fmt(cons["advice_tokens"]), cons["advice_pages"],
                  cons["advice_pages"], cons["advice_pages"] + ANCHOR_WORKSET_PAGES,
                  cons["pages"], cons["margin_pages"] + cons["reserve"]))
    out.append("三档建议：保守 %s / 平衡 %s / 激进 %s（贴线，不推荐）"
               % (fmt(cons["advice_tokens"]), fmt(bal["advice_tokens"]),
                  fmt(agg["advice_tokens"])))
    chosen = anchor_effective_spacing(combo)
    if on:
        out.append("实际下发：--long-anchor-spacing %d（+ --auto-long-anchors）" % chosen)
        need = chosen // ANCHOR_TOKENS_PER_PAGE + ANCHOR_WORKSET_PAGES
        if need > cons["pages"]:
            out.append("⚠ 所选 %dK（%d 页）+256 > 池 %d 页：按报告门槛放不下"
                       % (chosen // 1024, chosen // ANCHOR_TOKENS_PER_PAGE, cons["pages"]))
    else:
        out.append("开关为关 ⇒ 不下发任何锚旗标（以上为「若开启」的推荐值）")
    return out


ANCHOR_CAVEAT = (
    "⚠ 工作集 256 页是报告 §14.4 的推导值（tancau 原型），本仓未实测；\n"
    "⚠ 本仓该旗标控制「私有锚最小间距」，不是 tancau 的 32K 绝对步长；\n"
    "共享前缀目录已开启（--max-shared-prefixes 1，2026-11-24 起；原 0 为防打砖隔离）；\n"
    "   单条长文档（单 message）不产生私有锚，需多轮/多 message 才有边界。\n"
    "⚠ 与报告 §14.13 表格的两处差异：本启动器按 ①公式法（最大 2 次幂）算，\n"
    "   32K 池激进档得 16K、256K 池激进档得 128K；表里 8K/192K 是 ②查表草案值\n"
    "   （192K 非 2 次幂，报告自标「示例值，未验证」），需实机扫描后才能定案。"
)

def anchor_info_text(combo):
    return "\n".join(anchor_calc_lines(combo)) + "\n" + ANCHOR_CAVEAT


def anchor_tip_text(combo):
    return "长前缀锚：把第 N 个 token 处的 KV 标成可复用，让下一轮少做 prefill。\n\n" \
           + "\n".join(anchor_calc_lines(combo)) + "\n\n" + ANCHOR_CAVEAT \
           + "\n\n选择「自动」时，换 KV 池档位会立刻重算推荐值（本提示同步刷新）。"


HOSTKV_OPTIONS = {
    "16384": ("16384（★本线定稿）", ["--host-kv-mib", "16384"]),
    "8192":  ("8192",            ["--host-kv-mib", "8192"]),
    "32768": ("32768（主机内存够大时可试）", ["--host-kv-mib", "32768"]),
}
PREFILL_OPTIONS = {
    "1024": ("1024（官方默认）", ["--prefill-chunk", "1024"]),
    "512":  ("512（★本线定稿 · 省 workspace）", ["--prefill-chunk", "512"]),
    "2048": ("2048",           ["--prefill-chunk", "2048"]),
}
# 三模型均按思考档运行；Coder390 是 **EfficientThink**，思考是其核心能力，默认 high。
#    "思考不额外占显存"（只是多生成 token）—— 关思考既不省显存、也没好处。
THINK_OPTIONS = {
    "none":   ("none（关思考 · 仅 A/B 对照）", ["--default-reasoning-effort", "none"]),
    "low":    ("low",                      ["--default-reasoning-effort", "low"]),
    "medium": ("medium（省 token）",        ["--default-reasoning-effort", "medium"]),
    "high":   ("high（★本线定稿 · EfficientThink 必开）", ["--default-reasoning-effort", "high"]),
    "off":    ("--no-thinking（强制关 · 仅对照）", ["--no-thinking"]),
}
MAXOUT_OPTIONS = {
    "default": ("默认(65535)", []),
    "4096":    ("4096",     ["--default-max-tokens", "4096"]),
    "8192":    ("8192",     ["--default-max-tokens", "8192"]),
    "16384":   ("16384",    ["--default-max-tokens", "16384"]),
    "32768":   ("32768（★本线定稿）", ["--default-max-tokens", "32768"]),
    "1024":    ("1024",     ["--default-max-tokens", "1024"]),
}
# 视觉：当前三件双头件（q2lynn/swift/gsq）均含视觉塔；历史 iq4nl 件没有 vision 组件 ->
#   对无视觉件传任何 --vision* 都会启动即挂：
#   "Qwen3.5 config: missing component vision"（2026-10-10 实测，日志 serve_20261010_025432）。
#   => validate() 会对「模型不含视觉 + 开了视觉」直接告警，这是防该坑的关键。
# 实测（构建史 §三·十，2026-10-10）：官方版 + --vision-cpu 起服成功，
# weights 12.3→12.5 GiB、runtime 1.44 GiB、free 663.4 MiB，**设备视觉显存占用为零**；
# 代价：图片被压到 256 merged tokens（约 512x512）、CPU 编码慢（one to a few seconds）。
# iq4nlvis + 视觉：★2026-10-11 实测 55,296 池 + --vision-cpu 成功（free 490.4 MiB；DSH 识图 26.9s 正常）。
#   挂账 39 已销案（2026-10-11 凌晨 CodeBuddy 实测）：视觉 + hemostat=on 起服且功能正常
#   （scatter 断言在现役引擎 3b9dc83 不存在），视觉无需再强制 growth（growth 已判死）。
VISION_OPTIONS = {
    "on":      ("开·GPU 编码器（视觉塔常驻显存 ~1.4G；需含视觉模型）", ["--vision"]),
    # ★2026-10-13 本线定稿（用户令）：5 图 10 请求零错；稳态不占设备显存（塔住 host pinned 282 MiB）；
    # 打图窗口期设备借用实测峰值 +44 MiB（150ms 采样，短窗可能低估）；首图 prepared 0.3-0.7s、同图复用 40-60ms、
    # 首图 TTFT 1.3-6.3s / 复用轮 0.4-1.0s。对照：cpu=每图编码 15.7-26.9s 且图压 256 token；resident=16G 装不下（差 303MB）。
    "overlay": ("开·主机内存 overlay（★定稿：稳态 0 占用 / 打图窗借+44MiB / 首图 0.3-0.7s）", ["--vision", "--vision-residency", "overlay"]),
    "cpu":     ("开·CPU 编码器（★不占设备视觉显存；需含视觉模型）", ["--vision-cpu"]),
    "off":     ("关（纯文本配置 · 非默认）",   []),
}
SAMPLE_OPTIONS = {
    "shipped":  ("官方(0.7/0.9/20, presence0)（★本线定稿）", ["--presence-penalty", "0", "--temperature", "0.7", "--top-p", "0.9", "--top-k", "20"]),
    "thinking": ("思考档(1.0/0.95/20)",          ["--presence-penalty", "0", "--temperature", "1.0", "--top-p", "0.95", "--top-k", "20"]),
    "greedy":   ("贪心(greedy)",                 ["--greedy"]),
}
# KV 止血档（2026-10-10 定案，构建史 §三·十五）：growth 在深超池下把输出砍在 ~4,096 租约窗口
# （bounded completion）⇒ DSH 撞墙直接根因，已完全移除；当前仅 on/off 两档。
# CUDA Graph 预算档（2026-10-11，构建史 §三·十八 §1）：
#   机制 = 把"一步 decode 的全部 kernel 序列"录制成图重放，省逐 kernel 启动开销；
#   预算 = 驱动侧图状态显存。档位越大驻留图越多，runtime 预留越大。
#   实测（5080）：128 = 64K 池起服过线且 decode 101.1（基线 101-104，batch=1 零代价）——★定稿；
#   64/32 = 桌面挤时递降（32 = 视觉+64K+桌面 1.4GiB 极限档，2026-10-11 12:18 实测）；
#   off = --no-cuda-graph 完全禁用（省全部 graph 预算，decode 有损，最后手段）。
GRAPH_OPTIONS = {
    "192":  ("192 MiB（旧注称 SWIFT 硬要求，2026-11-14 复测作废：graph64 下六臂池上限全部起服成功）", ["--cuda-graph-allowance-mib", "192"]),
    "128":  ("128 MiB（64K池实测零代价 · 非默认）", ["--cuda-graph-allowance-mib", "128"]),
    "64":   ("64 MiB（★定稿·六臂同口径）",         ["--cuda-graph-allowance-mib", "64"]),
    "32":   ("32 MiB（极限·桌面挤时）",           ["--cuda-graph-allowance-mib", "32"]),
    "off":  ("off（禁用·最后手段，decode 有损）", ["--no-cuda-graph"]),
    "auto": ("auto（按 profile 自动·大池时或拒启）", []),
}
# 2026-11-07：预算算术开关（--wddm-budget-arithmetic-only）
#   作用：把 KV 预算口径从「权重加载后的 cudaMemGetInfo free」换成
#        「total − 权重 arena − 512 MiB」，不改任何分配代码，只改纸面预算。
#   实测（build-1208b / 126,976 上限）：不给此旗标 = 与现役件逐字同行为；
#        给了以后 102,400 可起（free 0 B），逐档到 126,976 仍 listening，131,072 FATAL。
#   ⚠ 只有 build-1208b 及以后的新件认识这个旗标；现役件 F814B07A 传了会报 unknown option。
ARITH_OPTIONS = {
    "off": ("off（预算取 cudaMemGetInfo free · ≤96k 池可起）", []),
    "on":  ("on（★默认·仅新件·预算取 total−权重−512MiB，可到 100K~124K）",
            ["--wddm-budget-arithmetic-only"]),
}
HEMOSTAT_OPTIONS = {
    "on":     ("开（★定稿 20261010 · 仅防崩，去 growth）", ["--recover-invariant-failures"]),
    # 2026-10-31：legacy（含 growth）已删——深超池把输出砍在 ~4,096 租约窗口，已判死。
    "off":    ("关（官方 bat 原样）",                       []),
}
# 思考预算档：--default-thinking-budget N —— 治“思考墙死循环”（xhigh 思考烧光输出预算 → 空正文）。
# 这是服务端(argv)级设置；20261008 引擎 S3 起 OpenAI chat 端点**已解析**请求里的 thinking_budget 字段
# （openai_chat_request.cpp:955-982，≥1024、0/null=不设），且请求值优先于服务端默认（translate.cpp:426-428）
# —— 旧注释“OpenAI 不解析”已过时（2026-10-10 审核发现，构建史 §三·十四）。
TB_OPTIONS = {
    "none":   ("无（不设上限 · 有思考墙风险）",      []),
    "8000":   ("8000",          ["--default-thinking-budget", "8000"]),
    "12000":  ("12000",         ["--default-thinking-budget", "12000"]),
    "16000":  ("16000（★本线定稿 · 防思考墙）",  ["--default-thinking-budget", "16000"]),
    "24000":  ("24000",         ["--default-thinking-budget", "24000"]),
    "32000":  ("32000",         ["--default-thinking-budget", "32000"]),
}
CONC_OPTIONS = {
    "1": ("1（★本线定稿 · 单路确定性）", ["--max-concurrency", "1"]),
    "2": ("2",                ["--max-concurrency", "2"]),
    "4": ("4",                ["--max-concurrency", "4"]),
}
PRESERVE_OPTIONS = {
    "off": ("关（★本线定稿）", []),
    "on":  ("开（保留思考）", ["--preserve-thinking"]),
}

REQLOG_OPTIONS = {
    # 2026-10-13 夜（TELE 复核缺口 #3 闭环）：Stage 0 请求/区间日志仪器。
    #   on = 写 work\data\reqlog_serve_<端口>_<时间戳>.jsonl（逐窗 host_work / rounds / tok 分解；配套 scripts\stage0_read.py 读数）；
    #   文件名由 build_command 按端口动态生成（区分多实例）；纯观测，无性能影响。
    "off": ("关（默认）", []),
    "on":  ("开·写 work\\data\\reqlog_serve_<端口>_<时间戳>.jsonl（Stage 0 仪器）", []),
}

DIMENSIONS = [
    # 2026-11-07 用户令：显示通道（auto 自动检测；igpu/dgpu 手动声明）——不产生引擎旗标，仅用于上限校验与提示
    ("channel", "显示通道", CHANNEL_OPTIONS),
    ("model",  "模型",            MODEL_OPTIONS),   # 2026-10-10: 模型是第一选择（iq4nlvis 含视觉组件，2026-10-11 实测）
    ("spec",   "档位 / 投机解码", SPEC_OPTIONS),
    ("adaptivemtp", "投机自适应", ADAPTIVE_MTP_OPTIONS),   # 2026-10-31：--adaptive-mtp（仅 spec=mtp 生效）
    # 2026-10-31 更正：async 不在 DIMENSIONS 是**刻意**的——它在顶部星窗独立框
    # （d9c69a6「旗舰开关置顶」，row(star,"async")）。今天误判"从未注册"并重复加进 DIMENSIONS，现撤回。
    # async 一直可用：DIM_LABEL/DIM_TABLE/valid_keys 均含它。
    ("asyncdepth", "异步深度(批)", ASYNC_DEPTH_OPTIONS),   # 2026-10-19 用户令：A/B 之外可选在飞批数（默认 2）
    ("kv",     "KV 类型",         KV_OPTIONS),
    ("fp16state", "GDN 状态精度",  FP16STATE_OPTIONS),   # 2026-10-20：FP32/FP16 recurrent state（#37/#47 过门实验）
    ("ctx",    "上下文",          CTX_OPTIONS),
    ("kvcap",  "KV 容量",         KVCAP_OPTIONS),
    ("kvwindow", "KV 工作窗口",      KVWINDOW_OPTIONS),
    ("retrieve", "KV 检索量",        RETRIEVE_OPTIONS),
    ("privcont", "私有续接目录",      PRIVCONT_OPTIONS),
    ("anchor", "长前缀锚开关",     ANCHOR_OPTIONS),      # 2026-11-06 用户令
    ("anchorsize", "锚大小",       ANCHOR_SIZE_OPTIONS),  # 2026-11-06 用户令
    ("graph",  "CUDA Graph 预算", GRAPH_OPTIONS),
    ("arith",  "预算算术(仅新件)", ARITH_OPTIONS),   # 2026-11-07：--wddm-budget-arithmetic-only
    ("hostkv", "主机 KV (MiB)",   HOSTKV_OPTIONS),
    ("prefill","prefill 块",      PREFILL_OPTIONS),
    ("think",  "思考模式",         THINK_OPTIONS),
    ("tb",     "思考预算",         TB_OPTIONS),
    ("maxout", "输出上限",        MAXOUT_OPTIONS),
    ("vision", "视觉",            VISION_OPTIONS),
    ("sample", "采样",            SAMPLE_OPTIONS),
    ("conc",   "并发",            CONC_OPTIONS),
    ("preserve","保留思考",        PRESERVE_OPTIONS),
    ("hemostat", "止血(B01)",     HEMOSTAT_OPTIONS),
    ("reqlog", "请求日志（Stage 0 仪器）", REQLOG_OPTIONS),   # 2026-10-13 夜新增
]
DIMENSIONS_MAP = {key: table for key, _label, table in DIMENSIONS}  # 联动用（2026-10-14）

# 默认组合（2026-12-09 路线2 生产档 = PRESET ②）：
#   model=swift / spec=k3 / kv=rk8v4 / ctx=256k / kvcap=115.2k / kvwindow=120k /
#   retrieve=34.5k / graph=64 / vision=overlay / arith=on / anchor=off / reqlog=off（2026-12-11 转正）。
#   依据：224,874 token 十二码 12/12（L3 232.0s；当前在役件 csd224 234.5s，构建史 §273），
#   池 1,800 页（115,200）落在 WDDM 快带。DFlash2 d5 @80k（struct 196.7）保留为 PRESET ① 速度基线。
#   历史：2026-11-14 默认曾是 SWIFT + d5 @80k（六臂同池速度最高）；2026-12-09 按路线2 改生产档。
DEFAULTS = {
    "model": "q2lynn",
    "channel": "auto",   # 2026-11-07：默认自动检测显示通道（igpu/dgpu 手动声明）
    "spec": "k3", "kv": "rk8v4",    "ctx": "256k", "kvcap": "84k", "hostkv": "16384",
    "kvwindow": "120k",   # 2026-12-09：生产档窗口 122,880（允许 > 池；L3/csd224 已实测）
    "retrieve": "34.5k",  # 2026-12-11 转正：34,560 token = 540 页/轮；五臂召回 + rows 三点对照背书（旧 122880 保留为对照档）
    "privcont": "1",      # 2026-11-14：私有续接只留 1 条，旧会话废块立即让位（引擎默认 2）
    "prefill": "512", "think": "high", "tb": "16000", "maxout": "32768", "vision": "overlay",
    "sample": "shipped", "conc": "1", "preserve": "off", "hemostat": "on",
    "graph": "64",      # 2026-11-08：所有实测上限都在 graph64 下取得；128 会多吃 64 MiB，
                        # 把 CODER390 86,016 的 63.5 MiB slack 吃光 -> FATAL
    "reqlog": "off", "async": "on", "asyncdepth": "2",
    "adaptivemtp": "off",  # 2026-10-31：投机自适应默认关（定稿 k3 固定不变；opt-in 开启，仅 spec=mtp 生效）
    "fp16state": "off",  # 2026-10-20 #47 条件档接入；**默认 FP32（关）—— 用户后令：默认应 FP32，fp16 作 opt-in 开关保留**
    "anchor": "off",       # 2026-12-11 用户裁决：默认关锚。单任务长期迭代按关锚口径验证，
                           # 开锚只省"下一轮 prefill"且未在真实长迭代里验证；GUI 可手动开。
                           # 旧注释保留：2026-11-24 曾改默认开（两轮 231s，turn2 5.1×），首轮 +18.9s 未受控。
    "anchorsize": "auto",  # 2026-11-06：默认按 KV 池推荐
    "arith": "on",         # 2026-12-09：生产档 115.2k 必须 arith（非 arith 高池起不来）；
                           # 旧默认 off 是 Coder390 32-51k 小池时代的设定
}

# v1 旧档位值 -> 新档位值 迁移表：旧 profile 的 spec 存的是 "dflash2"/"mtp"，
# 新档位内部值已改为 "d5"/"k3" 等；加载时自动迁移，避免旧命名组合失效。
LEGACY_VALUE_MAP = {
    ("spec", "dflash2"): "d5",   # 旧 profile 的泛称 -> 当前 DFlash2 甜点
    ("spec", "mtp"):     "k3",   # 2026-10-21：MTP 甜点由 k4 改 k3
}

# 2026-11-25（用户批·甲）：本表含历史实测数字。凡提示以「【口径 … 未复测】」开头者，
#   仅代表标注日期当时的机器/在役件/参数，换件后不得当作现值；
#   「构建史 §N」为可追溯出处，「无构建史出处」表示该数字仅存在于本文件注释，未经文档登记。
DIM_TIPS = {
    "channel": "【口径 2026-11-07 实测，未复测；无构建史出处】显示通道（不是引擎旗标，引擎改不了系统显示输出）。auto=读 nvidia-smi 判断；igpu=显示器接核显（5080 used ~60 MiB，桌面不占独显，推荐）；dgpu=显示器接独显（桌面占 ~1.1 GiB，池只能开小）。实测：同件同参数 65,536 池，引擎内 free 927.0 MiB(iGPU) vs 640.5 MiB(dGPU)。⚠ 只有核显通道能把那 ~1.1 GiB 还给引擎；独显通道拿不回来。",
    "anchor": "长前缀锚开关（2026-11-06 用户令）。开 = 下发 --auto-long-anchors + --long-anchor-spacing N + --max-long-anchors-per-continuation 4；关 = 完全不下发锚旗标，起服行为与旧版逐字一致（★默认关，2026-12-11 用户裁决；开为 opt-in）。\n**收益是「让下一轮少做 prefill」，不加速本轮 prefill**。\n⚠ 本仓 --long-anchor-spacing 是私有锚之间的最小间距，不是 tancau 的 32K 绝对步长；右侧信息区会按当前 KV 池给出推荐值与完整计算过程。",
    "anchorsize": "锚大小（--long-anchor-spacing，token）。**自动** = 按当前 KV 池容量算：池页数 − 工作集 256 页 − decode 余量 200 页，取不超过余量的最大 2 次幂（报告 §14.4 门槛 + §14.13 公式法）。也可手选 8K/16K/32K/64K/128K。\n⚠ 256 页工作集来自 tancau 原型推导，本仓未实测；推荐值仅供起步，需实机验证。\n⚠ --long-anchor-spacing 必须配 --auto-long-anchors，启动器开锚时已一并下发。",
    "adaptivemtp": "投机自适应（--adaptive-mtp）：每轮在 3..--draft-tokens 间按 drafts 实测存活率 + 轮成本自动选宽度（贪心输出不变）。**仅 --spec mtp（k1..k15）有效**，k0/DFlash2 不适用。2026-10-31 接入，实测数据待补。",
    "async": "异步页流水 A/B 开关（NINFER_ASYNC_DEMOTE）。**开**=默认（搬运与计算重叠，本线核心改进）；**关**=同步批回退（OFF 对照臂）。实测：单发超池打平（r=1.13）、深轮重载净收益成立（r=0.801，最深段≈2×）。改档需重启 serve；做 A/B 时只切这一项、其余不动。",
    "asyncdepth": "异步页流水深度（NINFER_ASYNC_DEMOTE_DEPTH）= 同时 in-flight 的 demote 批数，配合上面的 A/B 开关使用（开关关=同步回退，此时深度无效）。浅载三档实测（2026-10-19）：2 批 avg 187.1 > 同步 183.6 > 1 批 182.6——2 批最优、1 批半流水反而最差；**深载分档（3/4 批）尚未实测**，保守默认 2。",
    "fp16state": "【口径 2026-10-20 实测，未复测；构建史 §145】GDN 循环状态存储精度（--gdn-state-fp16）。**开**=状态以 FP16 存储（recurrence 仍 FP32 计算，仅轮间存储取整）；**关**=FP32（历史配置）。2026-10-20 IQ3_S 过门实测（构建史 §145）：收益=host state pinned **1.15 GiB→598.6 MiB（减半，≈550 MiB 池/上下文余量）**；质量=**agent 红线域 5/5 逐字全过**（代码/JSON/逐字复述/shell）+ **reasoning 8/8 全等**，开放式解释 prompt 6/8 条件档（p6/p7 各一处同义改写，如“图对象/图结构”）⇒ **默认 FP32（关）；fp16 按需 opt-in 开启**（用户 2026-10-20 后令：默认应 FP32，开关保留）；要绝对逐字复现的旧工作流请关。历史三件（sym3 / offi / S13）均实证支持该旗标；现役 5C976DFB 未单独复测（同源，按 opt-in 使用）。",
    "spec":   "【口径 2026-11-14 六臂，构建史 §222】投机解码（只加速解码），两种头互斥、换头必须换件。"
              "k0=无投机；k1..k15=MTP（K 越大猜得越多，引擎上限 15）；d1..d15=DFlash2（同理）。"
              "**512-token prompt / 四负载 / cache 0 同口径**："
              "DFlash2 甜点 **d5**（struct：SWIFT 196.7 / GSQ 183.7 / Coder390 140.6 tok/s）；"
              "MTP 甜点 **k3**（struct：SWIFT 161.4 / Coder390 149.5 / GSQ 141.6 tok/s）。"
              "d6/d7 与更深位明显变慢，验证成本增长快于收益。"
              "⚠ 旧注的「k3 = 282.4 tok/s、接受率 93.7%、K=4 最慢」来自 2026-10-21 独显+旧件，"
              "2026-10-26 已降级为 D 级（臂内方差 2.4×），**不要引用那两个数字**。"
              "⇒ 改档会改输出，以旧档为基准的逐字/golden 基线需重标。",
    "model":  "【口径 2026-11-14 六臂基准，未复测；构建史 §222】模型档（第一选择；换档自动带整套 KV/池/Graph/视觉参数）。"
              "**2026-12-09 起默认 SWIFT + MTP k3 @115.2k（路线2 生产档，224K 十二码 12/12）**；"
              "DFlash2 d5 @80k 是六臂同池速度最高（struct 196.7），已降为预设 ① 速度基线，不是默认。"
              "三件各自两个头，共 6 个甜点档（见上方场景预设）："
              "SWIFT（struct 161.4 MTP / 196.7 DF2）、GSQ-RCO IQ3_S（141.6 / 183.7，无微调底座+社区量化）、"
              "Coder390 Q2LynnStyle（149.5 / 140.6，代码特化但权重 14.02 GiB 使 DF2 池只有 40,960）。"
              "⚠ 旧注的「Coder390 = 默认·现役定稿」「Swift = 64K 池 + graph 192」均已作废。",
    "kv":     "KV 缓存精度。★当前定稿 rk8v4（8bit key + 4bit value）—— 六臂同口径基准（构建史 §222）"
              "全部在 rk8v4 下取得，默认档也用它，换精度后速度/池都不可与那张表直接比。"
              "rk2v4-e8 最省显存（2bit key），但精度最低，旧注称「本线定稿」是 rk2v4-e8 时代的说法，已过时；"
              "显存紧到装不下时可下探它。k8v4 为官方默认。",
    "ctx":    "上下文长度（--max-context，**逻辑上限**）。★定稿 256K = 262144（模型原生上限）。池外页由 KVMem 环下沉 host：生产档 115.2k 池实测 224,874 token 十二码 12/12（L3 232.0s / csd224 234.5s）；⚠ 引擎对 prompt>pool 会打『中段可能丢失、答案按未验证对待』警告，别把 12/12 当成对全语料的保证。",
    "kvwindow": "【口径 2026-11-14 实测，未复测；无构建史出处】KV 工作窗口（NINFER_KV_WINDOW）= ring 环一次能容纳多少 token 而不换页。"
                "**它同时决定三件事**：①环的显存预留页数（window/64 页）；②引擎是否允许 "
                "--kv-capacity < --max-context（不设它引擎强制要求池 ≥ 上下文并拒启）；"
                "③预算变量 NINFER_TERNARY_KVMEM_SCORE_BUDGET 的生效上限。"
                "**默认 120k = 122,880**（路线2 生产档；允许 > 池——1,800 页池已实测 224K 十二码）。"
                "**auto = 跟随池容量**（换池档时方便，但不再默认）。"
                "**32K = 旧默认，仅作对照**：2026-11-14 实测 42,276 的 prompt 在 32K 窗口下丢 149 块"
                "（9,536 token），扩到池容量后 skip 归零、prefill 53.3s→TTFT 砍半。"
                "（依据 evidence/repro/kv_window_matrix_28k_80k.md，7 次运行）"
                "⚠ 旧注『窗口>池必 FATAL』已被 ② 档（122,880 窗口 / 115,200 池）实测推翻；真正风险是环预留挤占预算，以起服日志为准。",
    "privcont": "私有续接目录（--max-private-continuations）= 最多同时记住多少条**独立对话链**的 KV 状态供下次续写命中。引擎默认 2×并发；本启动器默认 1。\n槽位四态：Free / ReservedMaterialization / Active / **Catalogued**；**Catalogued 就是废块**——旧对话被编目留档，占块不干活。\n**默认 1 的理由**：只记 1 条链，新会话进来旧链必须让位，废块立即释放；代价是同会话并行分支（subagent / 双窗口）切回去要重新 prefill。\n⚠ 与「异步深度」无关：那个是同时搬运的 demote 批数（NINFER_ASYNC_DEMOTE_DEPTH），这个是记住几条对话。",
    "retrieve": "【2026-11-22 刀5 已上线】打分不再每 chunk 全量重算：无压力期（n_blocks ≤ 池页数−256）按 8-chunk 周期刷新，压力区每 chunk 必打；"
                "实测（**池 110,592 = 108K 档**）：120K prompt 填充 493.5s→269.6s（1.83×）、24K 29.5s→14.0s；**122,880 真交付口径（2026-11-23 A 格：关格 env + 刀5 单变量）**：需配 `--prefill-chunk 512`，872.2s → 314.4s（2.774×）；⚠ 2026-11-22 记的 304.2s（g_122880_512）非交付口径（host KV 0 B / ring dense / 零检索），不得引用；天白 108K 口径为 chunk1024 + POOL_BLOCKS=1728。512 在 110,592 池会 ring OOM，1024 在 122,880 池会超预算 329 MB。池页数由启动器按当前池自动下发（NINFER_C7_LAZY_POOL_BLOCKS=池 token/64），"
                "漏配时引擎 fail-closed 退回旧版（只慢不出错）。\n\n" + "= **每个 prefill chunk** 从 host 侧 KV 恢复多少块到 device，不是总量。块 = 64 token：默认 122,880 名义 1,920 块/轮，实际受预算封顶（115.2k 池非压力 1,080 页 / 压力 1,720 页；120k 池 1,152 / 1,840；80k 池 768 / 1,200；40,960 池 384 / 560）；旧默认 32768 → 512 块/轮，日志体现为 `ring retrieve ... restored=N`。\n取舍：调大 ⇒ 每轮搬得多、轮数少；调小 ⇒ 每轮搬得少、轮数多。哪个更快取决于命中率：2026-11-27 同件同语料实测（p0，默认 64k vs 120k）——冷池 120K 168.7 s vs 168.1 s（Δ0.6 s）、池满二次 261.9 s vs 262.4 s（Δ0.5 s）⇒ 本池档下加大检索量代价可忽略；2026-12-09 起默认 122,880。\n**它不改变窗口容量**（那由「KV 工作窗口」定），只改变每轮搬多少。prompt 大于窗口时才会频繁换页，此时调大可能减少轮数、也可能因单轮搬运过重而更慢。",
    "kvcap":  "KV 池容量（--kv-capacity）= 显存里能直接读的 KV token 数（即「全速区间」）。"
              "**六档甜点（2026-11-14 六臂）+ 路线2 生产档（2026-12-09；每档都已扣掉视觉塔与两个投机头）：**"
              "MTP 头 → 生产默认 **115.2k**（1,800 页；224K 十二码 12/12，WDDM 快带）、上限 SWIFT/GSQ **124k**（126,976，131,072 FATAL）、Coder390 **84k**（86,016）；"
              "DFlash2 头 → SWIFT/GSQ **80k**（上限 90,112，94,208 FATAL）、Coder390 **40,960**（上限 40,960）。"
              "⚠ 上限值是「能起服」的边界，不是该用的值：90,112 只剩 13.6 MiB slack，80k 有 217.6 MiB。"
              "⚠ 池 < 上下文时超池部分走 host 往返（更慢），见 ctx 的匹配提示。"
              "旧注的「★定稿 51200」是 Coder390 小池时代的说法，已作废。auto = 按剩余显存最大化。",
    "graph":  "【口径 2026-11-08 实测，未复测；无构建史出处】CUDA Graph 预算（--cuda-graph-allowance-mib）= decode kernel 图重放的驱动侧显存。"
              "★定稿 **64**：2026-11-14 六臂同口径的全部池上限（126,976 / 90,112 / 86,016 / 40,960）"
              "都是在 graph64 下取得的，SWIFT 档不再需要 192（旧注「必须 192」实测作废）。"
              "128 会多吃 64 MiB，把 Coder390 86,016 的 63.5 MiB slack 吃光 → FATAL。"
              "桌面显存紧时降 32；off 完全禁用（decode 有损，最后手段）。",
    "arith":  "【口径 2026-11-07 实测；现役 5C976DFB 起服使用中】KV 预算算术（--wddm-budget-arithmetic-only）。off=按权重加载后的 free 算（旧件行为）；on=按 total−权重−512MiB 算，纸面预算约 4217 MiB，可把池推到 100K~124K。⚠ F814B07A 等旧件不认识该旗标；纸面预算高于真实供给，超卖部分靠 WDDM 吸收，126,976 时全卡仅剩 14 MiB 余量、cudaMemGetInfo free 已为 0，属刀尖档。",
    "hostkv": "Host 侧 KV 预算（MiB，--host-kv-mib）。官方默认 16384。",
    "prefill":"文本 prefill 分块（--prefill-chunk，128 的倍数）。官方默认 1024；本启动器默认 512（与 115.2k 生产池同口径；122,880 池下 1024 会超预算 329 MB）。",
    "think":  "思考模式。本启动器默认 high（EfficientThink 必开）；none 仅作 A/B 对照（关思考不省显存，只少生成 token）。启用思考后注意 §4.2 的“思考完空正文”已知问题。",
    "tb":     "思考预算上限（--default-thinking-budget，每回合最多思考 token）。治“思考墙死循环”：xhigh 思考烧光输出预算→空正文。越小越省时，审核/批量建议小；长逻辑建议大。20261008 引擎 S3 起 OpenAI 端点已解析请求里的 thinking_budget（请求值优先于服务端默认）。",
    "maxout": "服务端默认输出上限（--default-max-tokens）。"
              "池外部分走 host-backed（不是硬截断）；生产档池 115,200 + 引擎 overpool 230,400。"
              "当前预设池：40,960 / 81,920 / 115,200 / 122,880；单头上限另有 86,016 / 90,112 / 126,976。"
              "⚠ 超 pool 的 prompt 引擎会打『中段可能丢失』警告，答案按未验证对待；"
              "--kv-lease-growth 已判死（20261010 定案），hemostat 定稿档已移除它。",
    "vision": "视觉（多模态）。overlay=★默认（视觉塔驻 pinned 主机内存、仍走 GPU 算；稳态 0 设备占用，打图窗借约 44 MiB）；GPU=视觉塔常驻显存(~1.4G)；cpu=视觉塔走 CPU 线程、无设备视觉显存（引擎自动把 --vision-max-merged 压到 256，每图慢）。显存紧：优先 overlay，其次 cpu；不用视觉就关。",
    "sample": "采样预设。默认 = 官方值 0.7/0.9/20、presence 0。",
    "conc":   "并发请求数（--max-concurrency）。多请求吞吐用大值；单会话保持 1（确定性）。",
    "preserve":"保留已关闭回合的 assistant 推理（--preserve-thinking）。作用：多轮对话里，引擎默认把历史回合的思考段剥掉只留正文；开此开关后，历史 reasoning 全文也进后续轮的上下文——模型能看到自己前几轮怎么想的（长程追问链可能提质）。代价：思考段文本全部计入 KV 池 token 额度（每轮思考预算上限见『思考预算』，最高 16000×轮数），长对话下更快挤满池 ⇒ 更多 host 往返（贴边/谷风险↑）。显存澄清：不直接吃权重显存（模型 11.3 GiB 固定），吃的是池的 token 额度（间接压力）。**默认关的理由**：本线主力形态=单发/短多轮，无收益只有池压力；只有多轮长程推理链才值得开，且开了要盯池余量。",
    "hemostat":"KV 止血档（20261010 定案两档）：on=★定稿，仅 --recover-invariant-failures（出问题只废当前请求、不弄死引擎）；off=全关（官方 bat 原样）。legacy（含 --kv-lease-growth）已判死并从选项表移除。",
    "reqlog": "请求日志仪器（--request-log-jsonl 三旗，Stage 0）：开 = 逐窗落 work\\data\\reqlog_serve_<端口>_<时间戳>.jsonl"
              "（host_work / rounds / tok 分解，配套 scripts\\stage0_read.py 读数）。默认关；纯观测。",
}

# 命名组合预置（首次运行若无配置文件则落盘）
PRESET_PROFILES = {
    # ============================================================
    # 6 个甜点预设 = **3 个模型 × 2 个投机头**；⑦ 为在其后追加的实验档。
    # 依据：构建史 §222 六臂同口径基准（512-token prompt / 四类负载 / 每格 3 次 / cache 0 /
    #   核显通道 / graph64+arith）。数字为 struct（代码/JSON）负载的 decode tok/s。
    #
    # 【为什么每个模型两个档】MTP 头权重小 ⇒ 池可到 124k，适合长上下文；DFlash2 头多占
    #   1.38 GiB ⇒ 池掉到 80k，但同池速度快 20-35%。所以「同模型两个头」= 大池 vs 快，
    #   不是「新旧替代」。
    #
    # 【池档为什么不是上限】上限值是「能起服」的边界（如 SWIFT DF2 90,112 只剩 13.6 MiB
    #   slack）；生产档取 115.2k（1,800 页，WDDM 快带）而不是 124k 刀尖。要顶上限请手选 124k。
    # 【默认】②=生产默认；①保留为 80k 同池速度基线（struct 196.7），不是生产档。
    #
    # 【为什么全开 arith】这些池档在非 arith 下根本起不来（预算按 total−权重−512 算）。
    # ============================================================
    "① SWIFT · DFlash2 d5（80k 速度基线 · struct 196.7）": dict(
        DEFAULTS, model="swift", kv="rk8v4", kvcap="80k", graph="64",
        kvwindow="auto", retrieve="120k",
        vision="overlay", spec="d5", think="high", tb="16000", hemostat="on",
        reqlog="off", arith="on", **{"async": "on"}
    ),
    "② SWIFT · MTP k3（★默认生产 · 115.2k · struct 161.4）": dict(
        DEFAULTS, model="swift", kv="rk8v4", kvcap="115.2k", graph="64",
        kvwindow="120k", retrieve="34.5k",   # 2026-12-11 转正：预设②组合也走 34,560（540 页）
        vision="overlay", spec="k3", think="high", tb="16000", hemostat="on",
        reqlog="off", arith="on", **{"async": "on"}
    ),
    "③ GSQ · DFlash2 d5（80k · struct 183.7）": dict(
        DEFAULTS, model="gsq", kv="rk8v4", kvcap="80k", graph="64",
        kvwindow="auto", retrieve="120k",
        vision="overlay", spec="d5", think="high", tb="16000", hemostat="on",
        reqlog="off", arith="on", **{"async": "on"}
    ),
    "④ GSQ · MTP k3（大池 120k · struct 141.6）": dict(
        DEFAULTS, model="gsq", kv="rk8v4", kvcap="120k", graph="64",
        kvwindow="auto", retrieve="120k",
        vision="overlay", spec="k3", think="high", tb="16000", hemostat="on",
        reqlog="off", arith="on", **{"async": "on"}
    ),
    "⑤ Coder390 · MTP k3（84k · 实机口径）": dict(
        DEFAULTS, model="q2lynn", kv="rk8v4", kvcap="84k", graph="64",
        kvwindow="120k", retrieve="34.5k",
        vision="overlay", spec="k3", think="high", tb="16000", hemostat="on",
        reqlog="off", arith="on", **{"async": "on"}
    ),
    "⑥ Coder390 · DFlash2 d5（池仅 40k · struct 140.6）": dict(
        DEFAULTS, model="q2lynn", kv="rk8v4", kvcap="40960", graph="64",
        kvwindow="auto", retrieve="120k",
        vision="overlay", spec="d5", think="high", tb="16000", hemostat="on",
        reqlog="off", arith="on", **{"async": "on"}
        # 权重 14.02 GiB 最大 ⇒ DFlash2 池只有别件 45%，速度是池的代价不是头差
    ),
    # 2026-10-17 撤下的 13 个旧预设（大池64K/视觉×4/思考档/对照k0/贴边55296…）参数仍在
    #   构建史（§4.4、三·十六、§三·十九）+ git 历史；需要在下方维度区照抄即可。
    # 2026-11-14 移除两个「压力 · 20K 小池抓深谷」预设：与六臂甜点档冲突，且其参数
    #   （kvcap=20480 / graph192 / reqlog on）在维度区仍可手动复现。
}

# 2026-11-25（用户批·乙）：实验预设。与②逐项相同，唯一差别在下方 PRESET_ENV 里
#   注入 NINFER_KV_REUSE_HOSTBACKED=0（禁用超池 host-backed 复用）。
#   用途：隔离"锚/复用"实验变量。日常请用②——本档会让超池请求必然退回 Root 全量重算。
_EXP_NO_HOSTBACKED = "⑦ 实验 · 禁用超池复用（基于② · MTP k3 115.2k）"
PRESET_PROFILES[_EXP_NO_HOSTBACKED] = dict(
    PRESET_PROFILES["② SWIFT · MTP k3（★默认生产 · 115.2k · struct 161.4）"]
)

# ---------------------------------------------------------------
# 预设专属环境变量（2026-10-12）：只对同名预设追加，其余预设零影响。
#   KV_ENV 六开关对所有预设生效；这里是"某个档额外要的"两项：
#     NINFER_ASYNC_DEMOTE_DEPTH=2 = 挂账 46 v2.1 多批 in-flight 深度（实测 10+ 轮零降速）；
#     NINFER_DEMOTE_PROFILE=1     = demote 批级 profile 日志（纯诊断，不需要可删这一行）。
PRESET_ENV = {
    # 六档统一：v2.1 多批 in-flight 深度（挂账 46，实测 10+ 轮零降速）。
    # 预设名必须与 PRESET_PROFILES 的键逐字一致（下拉按名匹配）。
    "① SWIFT · DFlash2 d5（80k 速度基线 · struct 196.7）": {"NINFER_ASYNC_DEMOTE_DEPTH": "2"},
    "② SWIFT · MTP k3（★默认生产 · 115.2k · struct 161.4）": {
        "NINFER_ASYNC_DEMOTE_DEPTH": "2",
        # 路线2 生产档：窗口/检索与 rescue_v2_s2 / d3d12_l3 台账一致；
        #   超池 230,400 与引擎默认/日志一致（L3 未显式设该 env，日志即 230400）。
        "NINFER_KV_WINDOW": "122880",
        "NINFER_KV_RETRIEVE": "34560",
        "NINFER_TERNARY_KVMEM_OVERPOOL_TOKENS": "230400",
        # 2026-12-12 对齐契约门：CONSUME_OFF/SKIP_SYNC 曾设空串（注释"空=不设"），
        #   但空串键会被 start_guard 判为与契约(<未定义>)不同 → 每次起服都弹差异。
        #   engine_ctl 从不设这两个键（引擎已验证配置），故此处彻底不设=语义相同且过门。
        "NINFER_DEMOTE_PROFILE": "",
    },
    "③ GSQ · DFlash2 d5（80k · struct 183.7）":              {"NINFER_ASYNC_DEMOTE_DEPTH": "2"},
    "④ GSQ · MTP k3（大池 120k · struct 141.6）":            {"NINFER_ASYNC_DEMOTE_DEPTH": "2"},
    "⑤ Coder390 · MTP k3（84k · 实机口径）":             {"NINFER_ASYNC_DEMOTE_DEPTH": "2"},
    "⑥ Coder390 · DFlash2 d5（池仅 40k · struct 140.6）":    {"NINFER_ASYNC_DEMOTE_DEPTH": "2"},
    # 2026-10-19 注：DEPTH 已是 GUI 独立维度（"异步深度(批)"，默认 2）。经 env_for_launch 时 combo
    # 后于本表注入 ⇒ GUI 选择覆盖上表；本表仅在"不经 GUI 的 preset 直载路径"上兜底为 2。
    # 2026-11-25（乙）：实验档——禁用超池 host-backed 复用。KV_ENV 默认 1，本档覆盖为 0。
    "⑦ 实验 · 禁用超池复用（基于② · MTP k3 115.2k）": {
        "NINFER_ASYNC_DEMOTE_DEPTH": "2",
        "NINFER_KV_REUSE_HOSTBACKED": "0",
        # 与②保持“唯一差别=host-backed”不变式（2026-12-09 路线2参数同步）
        "NINFER_KV_WINDOW": "122880",
        "NINFER_KV_RETRIEVE": "34560",
        "NINFER_TERNARY_KVMEM_OVERPOOL_TOKENS": "230400",
        # 2026-12-12 与②保持"唯一差别=host-backed"不变式：CONSUME_OFF/SKIP_SYNC 同步删除
        #   （见②注释——空串键会被契约门判差异，engine_ctl 不设这两键）。
        "NINFER_DEMOTE_PROFILE": "",
    },
}


# ---------------------------------------------------------------
# 校验 / 命令构造
# ---------------------------------------------------------------
def _exe_guard(exe):
    """B1 护栏 + 现役位 sha16 校验。

    起服件不存在时必须显式告警（原缺陷：指向已清理文件却无声失败）。
    现役位（ENGINE_SELF）额外校验 sha16 == ENGINE_SELF_SHA16（2026-12-26 D 修复件
    DDBBB3E8ECA7F128）；其他件（lineage 归档等）只做存在性检查。
    """
    if exe and not os.path.exists(exe):
        return "⚠ 起服件不存在：%s —— 请检查 ENGINE_SELF / 登记册路径（现役位 = engine/self-built-20261008/ninfer-serve.exe；该目录同时是 16 件 DLL 目录）" % exe
    if exe and os.path.abspath(exe) == os.path.abspath(ENGINE_SELF):
        actual = _engine_file_sha16(exe)
        if actual is None:
            return "⚠ 现役件哈希读取失败：%s（期望 sha16=%s）" % (exe, ENGINE_SELF_SHA16)
        if actual != ENGINE_SELF_SHA16:
            return ("⚠ 现役件 sha16 不符：%s 实测 %s，期望 %s（D 修复件 DDBBB3E8ECA7F128）——"
                    "A3 转正前现役位仍为 906C14192D600643 属预期；转正后才可起服" % (exe, actual, ENGINE_SELF_SHA16))
    return None


_CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


def _engine_process_running():
    """True if ninfer-serve.exe is alive (its VRAM pollutes the baseline read)."""
    try:
        out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ninfer-serve.exe', '/NH'],
                             capture_output=True, timeout=8,
                             creationflags=_CREATE_NO_WINDOW).stdout
        return b'ninfer-serve' in out
    except Exception:
        return False


def detect_display_channel():
    """Return 'igpu' / 'dgpu' / 'unknown' from the 5080's idle occupancy.

    Clean read requires the engine to be stopped; otherwise 'unknown' is returned on purpose
    (a running engine can hold 15 GiB and would look like a heavy desktop).
    Thresholds come from measured baselines: iGPU 55-61 MiB, dGPU 1145 MiB.
    """
    if _engine_process_running():
        return 'unknown'
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used',
                              '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=8,
                             creationflags=_CREATE_NO_WINDOW).stdout.strip().splitlines()
        used = int(out[0].strip())
    except Exception:
        return 'unknown'
    if used <= 300:
        return 'igpu'
    if used >= 700:
        return 'dgpu'
    return 'unknown'


def resolve_channel(combo):
    """Requested channel if explicit, else the detected one (auto)."""
    want = str(combo.get('channel', 'auto'))
    if want in ('igpu', 'dgpu'):
        return want
    return detect_display_channel()



def validate(combo, exe=None):
    """返回告警列表（空 = 无告警）。"""
    exe = exe or ENGINE_SELF     # 2026-10-10: 与"下拉只留自编现役"一致（原为官方件）
    warns = []
    # 2026-12-11：在役件 = engine\self-built-20261008\ninfer-serve.exe（5C976DFB，支持 arith 与 C7 懒打分）。
    # 旧注释「ENGINE_SELF 已转正为 build-1208b 496D6070」为 2026-11 口径，已随换代作废。
    _pool_now = kv_pool_tokens_of(combo)
    # 2026-11-08：graph 额度与池容量的相容性。实测所有上限都在 graph64 下取得，
    # graph 每多 64 MiB 就从 slack 里扣 64 MiB（86,016 的 slack 只有 63.5）。
    # 2026-11-08：池 >= 100K 必须开 arith。实测无 arith 的 available 是 3433 MiB（核显），
    # 而 100,000 就需要 3486.6 MiB —— 必然 FATAL，但此前没有任何提示。
    if str(combo.get("arith", DEFAULTS["arith"])) != "on" and _pool_now >= 102400:
        warns.append(
            f"池 {_pool_now} 必须开 arith：无 arith 时 available 只有约 3433 MiB（核显通道），"
            f"而 102,400 的 requires 是 3486.6 MiB，起服必 FATAL。"
            f"请把「预算算术(arith)」设为 on，或把池降到 96K 及以下。")
    try:
        _g = str(combo.get("graph", "64"))
        _g_mib = int(_g) if _g.isdigit() else 0
        if _g_mib >= 128 and _pool_now >= 81920:
            _extra = _g_mib - 64
            warns.append(
                f"graph 额度 {_g_mib} MiB 比实测口径（64 MiB）多占 {_extra} MiB，"
                f"而当前池 {_pool_now} 的实测 slack 只有 30~80 MiB。"
                f"这个组合大概率起服即 FATAL（need > available）。"
                f"高池请把 graph 调到 64；要保留 {_g_mib} 就把池降到 80K 以下再试。")
    except (TypeError, ValueError):
        pass

    mx = str(combo.get("maxout", "default"))
    mx_val = 65535 if mx == "default" else (int(mx) if mx.isdigit() else 0)  # "default"=65535；非数字安全跳过（照老项目：不裸 int 转换）
    if mx_val > _pool_now:
        warns.append(f"输出上限({mx}) > 池 token 数({_pool_now})——官方默认允许；"
                     f"超池部分走 host-backed（引擎 overpool 230,400），不是硬截断。"
                     f"但引擎对 prompt>pool 会打『中段可能丢失』警告，答案需按未验证对待；"
                     f"要可复现的判据请把 prompt 控制在池内（≤{_pool_now}）。")
    if not os.path.exists(exe):
        warns.append(f"未找到引擎：{exe}")
    else:
        _guard = _exe_guard(exe)
        if _guard:
            warns.append(_guard)
    _mp = MODEL_PATHS.get(combo.get("model", DEFAULTS["model"]), MODEL_PATHS[DEFAULTS["model"]])
    if not os.path.exists(_mp):
        warns.append(f"未找到模型：{_mp}")
    # 2026-11-04：DFlash2 护栏（联动之外的第二道门，防 profile 手改）。
    _spec_v = str(combo.get("spec", DEFAULTS["spec"]))
    # 2026-11-08：改为按 <model>_dflash2 bundle 是否存在判断，新增带 DFlash2 头的档无需再改这里
    if _spec_v.startswith("d") and (str(combo.get("model", DEFAULTS["model"])) + "_dflash2") not in MODEL_BUNDLES:
        warns.append("DFlash2 头只有 SWIFT（swift15_iq3s_mtp+dflash2.ninfer）与 q2lynn（Qwen3.8-27B-Coder390-MTP+DFlash2.ninfer 双头件）具备；当前模型没有 <model>_dflash2 档"
                     "-> 引擎启动即拒（missing component dflash2）。请换 swift/q2lynn 或 MTP 档。")
    # 2026-11-06：超实测上限只告警、不阻止起服（用户要手试上限档，如 102400）
    # 2026-11-07 用户令：显示通道校验（通道不产生旗标，只决定上限与提示）
    try:
        _chan = resolve_channel(combo)
        _chan_tok = kvcap_tokens_of(combo)
        _model_key = str(combo.get("model", DEFAULTS["model"]))
        # 2026-11-08：通用化。原先只认 swift，导致 q2lynn 选 d* 时用 MTP 的 86,016 校验，
        # 实际 DFlash2 头上限只有 40,960（多占 1.2 GiB 权重）。
        _df_key = _model_key + "_dflash2"
        if _spec_v.startswith("d") and _df_key in MODEL_KVCAP_MAX_IGPU:
            _raw_key = _df_key
        else:
            _raw_key = _model_key
        if _chan == "igpu":
            _chan_cap = MODEL_KVCAP_MAX_IGPU.get(_raw_key)
            if _chan_cap and _chan_tok and _chan_tok > _chan_cap:
                warns.append(f"核显通道下 {_raw_key} 的实测上限是 {_chan_cap} token，"
                             f"当前池 {_chan_tok} 超了。继续起服大概率 FATAL"
                             f"（need > available），或起服即撞 0 余量。")
        elif _chan == "dgpu":
            _dgpu_cap = MODEL_KVCAP_MAX_DGPU.get(_raw_key)
            if _dgpu_cap and _chan_tok and _chan_tok > _dgpu_cap:
                warns.append(f"⚠ 当前是独显通道：桌面/浏览器占着 5080 约 1.1 GiB，"
                             f"{_raw_key} 的独显通道实测上限只有 {_dgpu_cap} token，"
                             f"当前池 {_chan_tok} 超了 {_chan_tok - _dgpu_cap}。"
                             f"那 1.1 GiB 在独显通道下拿不回来——要开大池必须把显示器接到核显"
                             f"（Windows 显示设置 / NVIDIA 控制面板），切到核显通道后上限是 "
                             f"{MODEL_KVCAP_MAX_IGPU.get(_raw_key, 0)}。"
                             f"注：arith 旗标下纸面预算与通道无关，但独显通道真实供给少 1.1 GiB，"
                             f"超卖更狠、更容易被 WDDM 页出。")
        elif _chan == "unknown":
            if _chan_tok and _chan_tok > 100000:
                warns.append("无法判断当前显示通道（引擎在跑或读不到 nvidia-smi）。"
                             "大池（>100K）只有核显通道能稳；请先停引擎，用「显示通道」维度显式声明 igpu/dgpu。")
    except Exception as _chan_err:
        warns.append(f"显示通道检测失败（{_chan_err}）——请显式选 igpu 或 dgpu。")

    _cap_v = MODEL_KVCAP_MAX.get(combo.get("model", DEFAULTS["model"]))
    _cur_tok = kvcap_tokens_of(combo)
    if _cap_v and _cur_tok and _cur_tok > int(_cap_v):
        warns.append(f"⚠ KV 池 {_cur_tok} 超过该模型实测上限 {_cap_v}："
                     "2026-11-07 实测（build-1208b）：无 arith 档 96K READY / 100K FATAL；"
                     "开 arith 档 100K~124K READY / 128K FATAL，天花板 126,976。"
                     "可以起服手试；arm 到 124K 时全卡仅剩 14MiB、cudaMemGetInfo free=0，属刀尖档。"
                     "vision overlay 借可驱逐权重尾部、不额外占 device 显存，关它无用。")
    if combo.get("model") == "swift" and _spec_v.startswith("d") and not os.path.exists(SWIFT_DFLASH2_MODEL):
        warns.append(f"未找到 DFlash2 件：{SWIFT_DFLASH2_MODEL}（§203 产物；如被清理请重跑 graft_dflash2.py）。")
    if combo.get("model") == "swift" and _spec_v.startswith("d"):
        # 2026-11-14 复测（核显 + arith + graph64，覆盖 §205/§203 的独显旧结论）：
        #   16,384 / 51,200 / 65,536 / 90,112 全部 READY；90,112 slack 13.6 MiB，
        #   且连续 5 个真实请求（229-token 输出）全成功；94,208 FATAL（need 3222.1 > avail 3133.9）。
        #   ⇒ 旧的「8192 未标定」「>=65,536 即 FATAL」两条均为独显+非 arith 时代，已删。
        _dflash_cap = kvcap_tokens_of(combo)
        if _dflash_cap is None:      # auto 池：起服前无法判断，交给引擎
            _dflash_cap = 0
        # 超上限由通道护栏统一报（见下方 _cap_max 段），此处只保留贴边提示，避免同一件事报两条。
        if _dflash_cap > 90112:
            pass
        elif _dflash_cap > 81920:
            warns.append(f"△ DFlash2 件 + 池 {_dflash_cap}：可起服但 slack 仅 13.6 MiB（90,112 实测），"
                         "桌面/浏览器显存上涨可能拒启；建议 80k（81920，slack 217.6 MiB）。")
    # ---- 2026-10-10 实测踩坑（日志 serve_20261010_025432）：模型与视觉必须配对 ----
    # 模型不含 vision 组件却传 --vision* -> 引擎启动即挂
    #   "Qwen3.5 config: missing component vision"（79 us 就失败，即"秒退"）。
    # 这是防该坑的关键告警：此前 GUI 没有 iq4nlvis 档，用户只能选无视觉模型 + 手动开视觉。
    _model = combo.get("model", DEFAULTS["model"])
    _vis = str(combo.get("vision", DEFAULTS["vision"]))
    if _vis != "off" and _model not in VISION_CAPABLE_MODELS:
        warns.append(f"模型【{_model}】不含 vision 组件，但你开了视觉（{_vis}）-> 引擎启动即挂："
                     f"Qwen3.5 config: missing component vision。"
                     f"要识图请选带视觉塔的档（q2lynn / swift / gsq 的双头件均含视觉塔）。")
    if _vis == "off" and _model in VISION_CAPABLE_MODELS:
        warns.append(f"模型【{_model}】带视觉塔但视觉档是关 -> 塔不会被加载（也不占显存）。"
                     f"要识图请开视觉档（推荐 overlay：稳态 0 设备占用、首图 0.3-0.7s；cpu 每图慢）。")
    _kv = str(combo.get("kvcap", DEFAULTS["kvcap"]))
    try:
        if int(str(combo.get("conc", "1"))) > 1:
            warns.append("★架构约束：KVMem 环（NINFER_KV_WINDOW）只支持 --max-concurrency 1"
                         "（环无法回收另一 lane 的设备页，并发>1 启动即拒，2026-10-11 实测）。"
                         "要多并发必须放弃 KVMem 环（unset NINFER_KV_WINDOW => 池必须 ≥ 逻辑上下文，"
                         "本卡不可行）——并发与 256K 深度/检索互斥，保持 1。")
    except ValueError:
        pass
    # 2026-11-14：旧「≥55,296 即贴边」是 Coder390 小池时代（51200 定稿）的阈值；现在常态池
    # 80k/124k，55,296 根本不贴边。改为按"该档实测上限"判定，上限表见 MODEL_KVCAP_MAX_*。
    _spec_for_cap = str(combo.get("spec", DEFAULTS["spec"]))
    _cap_key = _model + ("_dflash2" if _spec_for_cap.startswith("d") else "")
    _cap_table = MODEL_KVCAP_MAX_DGPU if combo.get("channel") == "dgpu" else MODEL_KVCAP_MAX_IGPU
    _cap_max = _cap_table.get(_cap_key) or _cap_table.get(_model)
    _cap_now = kvcap_tokens_of(combo) or 0
    if _cap_max and _cap_now:
        # "超上限"已由上面的通道护栏（核显/独显各一条）报出，这里不重复；
        # 只补"贴边"这一档。判定按"距上限不足 2,048 token"（≈70 MiB slack），
        # 不用百分比——0.95× 的宽度会让 120k(122,880) 和 80k(81,920) 这种留了余量的档也误报。
        if _cap_now <= _cap_max and (_cap_max - _cap_now) < 2048:
            warns.append(f"△ 池 {_cap_now:,} 距该档实测上限 {_cap_max:,} 不足 2,048 token"
                         f"（上限档 slack 仅 13–80 MiB），桌面/浏览器显存一涨就可能拒启；建议退一档留余量。")

    # ---- 2026-11-14：通道与上下文的「非致命提醒」合并成一条，避免一次弹三条黄字 ----
    # 两条都不是错误：auto 档按核显表校验，但切独显会 FATAL；上下文超池是 KVMem 环的正常工作模式
    # （超池部分下沉 host），只是会慢。合并后仍保留信息量。
    _notes = []
    if str(combo.get("channel", "auto")) == "auto" and _cap_now:
        _dmax = MODEL_KVCAP_MAX_DGPU.get(_cap_key) or MODEL_KVCAP_MAX_DGPU.get(_model)
        if _dmax and _cap_now > _dmax:
            _notes.append(f"池 {_cap_now:,} 仅核显通道可行（独显上限 {_dmax:,}，接独显会 FATAL）")
    try:
        _ctx_tokens = int(CTX_OPTIONS.get(str(combo.get("ctx", "256k")), ("", ["--max-context", "0"]))[1][1])
    except Exception:
        _ctx_tokens = 0
    if _ctx_tokens and _cap_now and _ctx_tokens >= _cap_now * 1.5:
        _notes.append(f"上下文 {_ctx_tokens:,} = 池的 {_ctx_tokens / float(_cap_now):.1f}×，超池部分走 host 往返"
                      f"（生产档 224K prompt 实测 TTFT 221s / 总 232-235s；池内短请求快得多）")
        if not str(combo.get("spec", "")).startswith("d"):
            _notes.append("长上下文可换 MTP 头 115.2k 生产档（124k 是刀尖上限）")
    if _notes:
        # 前缀用 ℹ（信息）而非 △（警告）：这两条不是错误，是当前档的固有代价。
        warns.append("ℹ " + "；".join(_notes) + "。")

    # ---- 2026-11-14：--adaptive-mtp 在代码层面只覆盖 MTP（mtp_adaptive.h / MtpAdaptiveBatchController /
    # mtp_signal 全为 mtp_ 前缀），DFlash2 头没有对应实现，开了是空转。----
    if str(combo.get("adaptivemtp", "off")) == "on" and _spec_for_cap.startswith("d"):
        warns.append("⚠ --adaptive-mtp 只对 MTP 头生效，当前 spec 是 DFlash2 档，此开关不起作用"
                     "（实测 adaptive 在 MTP struct 上 +5.5%、prose −12.8%，对 DFlash2 从未生效）。"
                     "要自适应请切 MTP 头（k3）。")
    # 挂账 39 已销案（2026-10-11 凌晨 CodeBuddy 实测）：视觉 + on 起服且功能正常，告警移除。
    # growth 已判死（超池撞墙根因），视觉不再需要 legacy 联动。
    if any(ord(c) > 127 for c in ROOT):
        warns.append("项目路径含非 ASCII 字符——引擎会以 invalid UTF-8 byte 启动即挂")
    return warns


# ---------------------------------------------------------------
# 显存需求账（2026-10-12 用户要求：选什么选项，就自动加出显存需求总量）
#   口径经本机 20+ 次起服日志标定（《精算-显存账与KV池》§0/§1），非拍脑袋：
#     need = 权重 + 视觉塔(仅 vision=on) + KV池 + 运行时 + CUDA graph   ← “加载前需求”
#     页 = 64 token；每页 MiB：rk2v4-e8 0.83 / rk4v4-e8·nvfp4 1.11 /
#                              k8v4·rk8v4 1.59 / int8·fp8 2.11 / bf16 4.08
#   实测吻合：64K 池 rk2v4-e8 + graph128 → 需求 14.92 GiB，本卡 15.92 GiB
#   ⇒ 起服前须有 ≈1.0 GiB 空闲（与“64K 池需净 GPU、桌面 ≤~1.0 GiB”实测一致）。
# ---------------------------------------------------------------
VRAM_PAGE_MIB = {
    "rk2v4-e8": 0.83, "rk4v4": 1.11, "rk4v4-e8": 1.11, "nvfp4": 1.11,  # rk4v4 未实测校准：暂借 rk4v4-e8=1.11 作保守上界（高估→不误判OK），待真机校准
    "k8v4": 1.59, "rk8v4": 1.59, "int8": 2.11, "fp8": 2.11, "bf16": 4.08,
}
VRAM_TOKENS_PER_PAGE = 64
# 每档权重（GiB）。**来源分三档，逐条标注**（2026-11-14 TELE 审核 §十二 要求：不许把推导写成实测）：
#   [实测] 起服日志 `loading weights` 行
#   [注释] 构建史/MODEL_BUNDLES 里记载的实测值，本表未独立复测
#   [推导] 由 [注释] 的差值关系推出，**无独立观测**
#   [未核] 只出现在显示标签里，无实测出处
#   带 "_dflash2" 后缀的键供 spec=d* 使用（vram_account 按 spec 选键）。
VRAM_WEIGHTS_GIB = {
    # [实测] 2026-11-27 serve_20261127_200713.log「loading weights | 11.3 GiB」= Swift MTP；
    #        test_win65k_42k.log「loading weights | 12.3 GiB」= 同一双头件跑 DFlash2 头。
    "swift": 11.30, "swift_dflash2": 12.30,
    # [推导] MODEL_BUNDLES["gsq_dflash2"].note 称「DFlash2 头 12.3 GiB，比 MTP 多 1.0」
    #        ⇒ MTP = 12.30 − 1.00 = 11.30。**未独立实测**，gsq MTP 起服后应按日志校正。
    "gsq": 11.30, "gsq_dflash2": 12.30,
    # [未核] q2lynn MTP 的 12.30 只来自 MODEL_OPTIONS 显示标签「12.3GiB」，无日志出处。
    # [注释] q2lynn_dflash2 = 14.02，出自 MODEL_BUNDLES["q2lynn_dflash2"].note。
    # ⚠ 未解矛盾（不掩盖）：14.02 − 12.30 = 1.72，而同处注释另称「DFlash2 头比 MTP 头多占 1.2 GiB」。
    #   两种可能：① 1.2 是旧件版本的差值，当前件已变；② 14.02/12.30 有一个不是同基准。
    #   **未定位前不得把 14.02 当精确值用于池上限判断**，只作显存账的保守上界。
    "q2lynn": 12.30, "q2lynn_dflash2": 14.02,
    "orig": 12.40,
}
VRAM_RUNTIME_GIB = 1.66          # 运行时/工作区（实测 runtime 行 1.44~1.66，取上界）
VRAM_VISION_GPU_GIB = 1.40       # vision=on 视觉塔常驻设备；overlay/cpu 走主机/CPU = 0
HOST_STATE_MIB = {"off": 1177.6, "on": 598.6}   # fp16 循环状态 host pinned（§145 实测：FP32 1.15 GiB / FP16 598.6 MiB）

_VRAM_GPU_CACHE = {"t": 0.0, "val": (None, None, False)}
_HOST_MEM_CACHE = {"t": 0.0, "val": (None, None)}   # 系统物理内存（总/可用 MiB）5 秒缓存


def _gpu_used_mib(max_age=5.0):
    """nvidia-smi 实测 (已用 MiB, 总 MiB, 是否有引擎在跑)；5 秒缓存（_refresh 每次选择都调）。"""
    now = time.time()
    cached = _VRAM_GPU_CACHE["val"]
    if cached[0] is not None and now - _VRAM_GPU_CACHE["t"] < max_age:
        return cached
    used = total = None
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total",
                            "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        a, b = r.stdout.strip().splitlines()[0].split(",")
        used, total = int(a.strip()), int(b.strip())
    except Exception:
        pass
    running = False
    try:
        # 2026-10-31 修：tasklist 的 IMAGENAME 不支持通配符，且当前件名是 infer-serve-RC2.exe
        #（不是 ninfer-serve.exe）⇒ 原检测永远 False，引擎在跑也当"未起"，余量报乐观值。
        # 改用 nvidia-smi 计算应用列表，匹配 infer-serve（含 RC2/RC3 等）。
        r = subprocess.run(["nvidia-smi", "--query-compute-apps=process_name",
                            "--format=csv,noheader"], capture_output=True, text=True, timeout=10)
        running = "infer-serve" in (r.stdout or "").lower()
    except Exception:
        pass
    _VRAM_GPU_CACHE.update({"t": now, "val": (used, total, running)})
    return used, total, running


def _host_mem(max_age=5.0):
    """系统物理内存（总 MiB, 可用 MiB）；5 秒缓存。失败返回 (None, None)。"""
    now = time.time()
    cached = _HOST_MEM_CACHE["val"]
    if cached[0] is not None and now - _HOST_MEM_CACHE["t"] < max_age:
        return cached
    total = avail = None
    try:
        import ctypes
        class _MEM(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = _MEM(); m.dwLength = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            total = m.ullTotalPhys / 1048576.0
            avail = m.ullAvailPhys / 1048576.0
    except Exception:
        pass
    _HOST_MEM_CACHE.update({"t": now, "val": (total, avail)})
    return total, avail


def vram_account(combo):
    """按当前选择实时算显存账（设备 GPU + 主机内存两栏，分别返回）。返回 (设备文本, 主机文本, 判定色)；绿=OK，橙=紧张/不够/未知。"""
    # 2026-11-14 修 A3/A4：fallback 全部改引用 DEFAULTS，权重按 spec 选键。
    _c = dict(DEFAULTS)
    _c.update({k: v for k, v in (combo or {}).items() if v is not None})
    model = str(_c["model"])
    dtype = str(_c["kv"])
    page = VRAM_PAGE_MIB.get(dtype, 1.59)
    cap = str(_c["kvcap"])
    # 池值必须经 KVCAP_OPTIONS 取真实 token 数：档位键有 "64k"/"32k" 这类写法，本身不是数字
    # （真实值在 argv 里 = ["--kv-capacity", "65536"]）。2026-10-12 实测抓到该 bug。
    _cap_argv = _argv_of(KVCAP_OPTIONS, cap, DEFAULTS["kvcap"])
    cap_num = _cap_argv[1] if len(_cap_argv) >= 2 and _cap_argv[1].isdigit() else None
    # DFlash2 头比 MTP 头多占显存，权重表按 spec 选键（A4）
    _wkey = model + "_dflash2" if str(_c["spec"]).startswith("d") else model
    weights = VRAM_WEIGHTS_GIB.get(_wkey) or VRAM_WEIGHTS_GIB.get(model) or 12.30
    vis_gib = VRAM_VISION_GPU_GIB if str(_c["vision"]) == "on" else 0.0
    g = str(_c["graph"])
    graph_gib = 0.0 if g == "off" else (int(g) if g.isdigit() else 64) / 1024.0
    if cap_num is not None:
        pages = int(cap_num) / float(VRAM_TOKENS_PER_PAGE)
        pool_gib = pages * page / 1024.0
        pool_txt = "池 %s tok %.2f" % (cap_num, pool_gib)
    else:
        pool_gib = 0.0
        pool_txt = "池 auto（按剩余显存最大化，无法预算）"
    need = weights + vis_gib + pool_gib + VRAM_RUNTIME_GIB + graph_gib
    parts = "权重 %.2f" % weights
    if vis_gib:
        parts += " + 视觉塔 %.2f" % vis_gib
    parts += " + %s + 运行时 %.2f + graph %.2f" % (pool_txt, VRAM_RUNTIME_GIB, graph_gib)
    # ---- 主机内存账（host KV 预算 + fp16 循环状态；fp16 省的就是这块，不是 GPU 显存）----
    _hk = _argv_of(HOSTKV_OPTIONS, str(_c["hostkv"]), DEFAULTS["hostkv"])
    hostkv_mib = int(_hk[1]) if len(_hk) >= 2 and _hk[1].isdigit() else 16384
    state_mib = HOST_STATE_MIB.get(str(_c["fp16state"]), HOST_STATE_MIB["off"])
    host_need_gib = (hostkv_mib + state_mib) / 1024.0
    _htot, _hav = _host_mem()
    _hmargin = None
    if _hav is not None:
        _hfree = _hav / 1024.0
        _hmargin = _hfree - host_need_gib
        host_txt = "主机：需求 ≈ %.2f GiB（hostkv %.2f + 状态 %.2f）｜ 可用 %.1f → 余量 %+.1f" % (
            host_need_gib, hostkv_mib / 1024.0, state_mib / 1024.0, _hfree, _hmargin)
    else:
        host_txt = "主机：需求 ≈ %.2f GiB（hostkv %.2f + 状态 %.2f）｜（系统内存不可用，余量未知）" % (
            host_need_gib, hostkv_mib / 1024.0, state_mib / 1024.0)
    used, total, running = _gpu_used_mib()
    if used is None:
        return ("显存：需求 ≈ %.2f GiB ＝ %s ｜（nvidia-smi 不可用，余量未知）" % (need, parts),
                host_txt, "#b07a20")
    free = (total - used) / 1024.0
    margin = free - need
    verdict = "OK" if margin > 0.35 else ("紧张" if margin > 0.05 else "不够")
    if _hmargin is not None and _hmargin < 0.5:   # 设备 OK 不代表主机够（hostkv 16G + 状态）
        verdict = "紧张"
    color = "#4a6b4a" if verdict == "OK" else "#b07a20"
    tail = "｜⚠ 有引擎在跑，可用量含其占用（判余量请先停服）" if running else ""
    dev_txt = "显存：需求 ≈ %.2f GiB ＝ %s ｜ 可用 %.2f（已用 %d/%d MiB）→ 余量 %+.2f 【%s】%s" % (
        need, parts, free, used, total, margin, verdict, tail)
    return (dev_txt, host_txt, color)


def _argv_of(table, value, fallback_key):
    """安全取某维度参数（照老项目 D8）：未知/缺失值回退到默认项，避免裸下标 KeyError 崩 GUI。"""
    ent = table.get(value)
    if ent is None:
        ent = table.get(fallback_key)
    return ent[1] if ent else []


def build_command(combo, port=PORT_DEFAULT, exe=None):
    """返回 (exe, argv)。argv 为引擎参数（不含 exe）；与实测起服成功的定稿命令逐字一致（构建史 §4.4 / 三·九），另含 B01 止血两旗（hemostat=on，可关）。
    取值一律经 _argv_of() 回退（照老项目 D8），profile 含旧/未知键值也不 KeyError。
    exe=None 时用自编现役（ENGINE_SELF，本线唯一现役引擎）。"""
    exe = exe or ENGINE_SELF     # 2026-10-10: 与"下拉只留自编现役"一致（原为官方件）
    # 2026-11-14 修 A1/A2/A3（TELE 审核 §十一）：
    #   ① 原先每个维度都自带一个历史 fallback（kvcap→51200 / graph→128 / arith→off /
    #      spec→k3 / vision→off / think→none / tb→none / model→q2lynn），而 DEFAULTS 早已是
    #      80k/64/on/d5/overlay/high/16000/swift。旧 profile 缺键时会拼出一条 2026-10 的历史命令。
    #      ⇒ 现在统一以 DEFAULTS 为唯一兜底，combo 只负责覆盖。
    #   ② spec 的旧值（"dflash2"/"mtp"）原先不过 LEGACY_VALUE_MAP，_argv_of 会把它当成
    #      "不在表里" 而回退 fallback —— 于是 "dflash2" 变成 MTP k3。_load_profile 有迁移、
    #      build_command 没有，这是第二个副本遗漏。现在两条路径共用同一张迁移表。
    _c = dict(DEFAULTS)
    _c.update({k: v for k, v in (combo or {}).items() if v is not None})
    _c["spec"] = LEGACY_VALUE_MAP.get(("spec", _c.get("spec")), _c.get("spec"))
    model_path = MODEL_PATHS.get(_c["model"], MODEL_PATHS[DEFAULTS["model"]])   # 2026-10-10: 模型档（位置参数）
    model_id = MODEL_IDS.get(_c["model"], MODEL_IDS[DEFAULTS["model"]])   # 2026-10-19 BUG 修复：按档映射
    # 2026-11-04 用户令：SWIFT + DFlash2（spec=d*）⇒ 换 DFlash2 件（与 MTP 件互斥，§203）。
    _spec_key_cmd = str(_c["spec"])
    # 2026-11-14：双头件已合并（MODEL_PATHS["swift"] 与 SWIFT_DFLASH2_MODEL 是同一文件），
    #   原先在此把 model_id 覆盖成 "swift-1.5-dflash2"，导致同一件出现两个 ID
    #   （spec=d* 用短名、spec=mtp 用长 MTP 名），客户端必须按 spec 改名才能请求。
    #   现统一走 MODEL_IDS，本段只保留 path 防御（万一将来件名再变）。
    if _c.get("model") == "swift" and _spec_key_cmd.startswith("d") and _spec_key_cmd != "d0":
        model_path = SWIFT_DFLASH2_MODEL
    argv = [model_path, "--host", "127.0.0.1", "--port", str(port), "--model-id", model_id]
    argv += _argv_of(CTX_OPTIONS,     _c["ctx"],      DEFAULTS["ctx"])
    argv += _argv_of(KVCAP_OPTIONS,   _c["kvcap"],    DEFAULTS["kvcap"])
    argv += _argv_of(GRAPH_OPTIONS,   _c["graph"],    DEFAULTS["graph"])
    argv += _argv_of(ARITH_OPTIONS,   _c["arith"],    DEFAULTS["arith"])
    argv += _argv_of(KV_OPTIONS,      _c["kv"],       DEFAULTS["kv"])
    argv += _argv_of(PRIVCONT_OPTIONS, _c["privcont"], DEFAULTS["privcont"])   # 私有续接目录容量
    argv += _argv_of(FP16STATE_OPTIONS, _c["fp16state"], DEFAULTS["fp16state"])
    argv += _argv_of(HOSTKV_OPTIONS,  _c["hostkv"],   DEFAULTS["hostkv"])
    argv += _argv_of(PREFILL_OPTIONS, _c["prefill"],  DEFAULTS["prefill"])
    argv += _argv_of(SPEC_OPTIONS,    _c["spec"],     DEFAULTS["spec"])
    # 2026-10-31：投机自适应只对 --spec mtp（k1..k15）生效；k0/dflash2 加 --adaptive-mtp 会被引擎拒启
    _spec_key = str(_c["spec"])
    if _c.get("adaptivemtp") == "on" and _spec_key.startswith("k") and _spec_key != "k0":
        argv += _argv_of(ADAPTIVE_MTP_OPTIONS, "on", DEFAULTS["adaptivemtp"])
    argv += _argv_of(VISION_OPTIONS,  _c["vision"],   DEFAULTS["vision"])
    argv += _argv_of(MAXOUT_OPTIONS,  _c["maxout"],   DEFAULTS["maxout"])
    argv += _argv_of(THINK_OPTIONS,   _c["think"],    DEFAULTS["think"])
    argv += _argv_of(TB_OPTIONS,      _c["tb"],       DEFAULTS["tb"])
    argv += _argv_of(CONC_OPTIONS,    _c["conc"],     DEFAULTS["conc"])
    # 挂账 #43 守护（2026-10-20）：host 状态镜像槽按 3× 并发给余量。
    #   zxz v33 实测：n16 时 16 槽耗尽 ⇒ 逐路串行驱逐 ⇒ TTFT 47ms→3.9s；16→48（3×）认证 1125 轮 0 退化。
    #   我方 C=1 ⇒ 3×1=3 < 引擎默认 8 ⇒ 不追加旗标（保证与定稿命令逐字一致）；
    #   C≥4 才显式抬到 3×C（如 C=4→12）。注：KVMem 环架构下 C>1 本就会被引擎拒启，
    #   此处为"关环/未来多路"预留守护，不改变当前生产行为。
    try:
        _conc = int(str(_c["conc"]))
    except Exception:
        _conc = 1
    _state_slots = max(8, 3 * _conc)
    if _state_slots > 8:
        argv += ["--host-state-slots", str(_state_slots)]
    argv += _argv_of(PRESERVE_OPTIONS, _c["preserve"], DEFAULTS["preserve"])
    # 2026-11-06 用户令：长前缀锚开关 + 大小（自动档按 KV 池算推荐值）
    if _c.get("anchor") == "on":
        argv += ["--auto-long-anchors",
                 "--long-anchor-spacing", str(anchor_effective_spacing(_c)),
                 "--max-long-anchors-per-continuation", "4"]
    if _c.get("reqlog") == "on":   # 2026-10-13 夜：Stage 0 仪器（文件名按端口）
        argv += ["--request-log-jsonl", os.path.join("work", "data",
                                                     "reqlog_serve_%s_%s.jsonl" % (port, time.strftime("%Y%m%d_%H%M%S"))),
                 "--request-log-max-mib", "256", "--request-log-keep", "2"]
    # 2026-11-24 交付口径：1 = 开启共享前缀目录（原 0 为防打砖隔离）。
    # 实测：turn2 55.4s（cache 119,676）vs 刀5 同形态 284.1s ⇒ 5.1×；两轮合计 231.0s。
    argv += ["--max-shared-prefixes", "1"]
    argv += _argv_of(SAMPLE_OPTIONS,  _c["sample"],   DEFAULTS["sample"])
    argv += _argv_of(HEMOSTAT_OPTIONS, _c["hemostat"], DEFAULTS["hemostat"])   # B01 止血（E5 决定：默认开）
    return exe, argv


def _kvwindow_env(combo):
    """按 kvwindow 维度推导 window / score_budget / retrieve 三件套（2026-11-14）。

    auto = 池容量（上限 131072）；显式档 = 该档值。
    score_budget 恒 >= 262144（预算大于窗口无害，实际受池页数限制）。
    retrieve = min(65536, max(8192, win//2))，实测 52K prompt 下 32768 比 8192 快 63%。
    """
    key = str((combo or {}).get("kvwindow", "auto"))
    if key not in KVWINDOW_OPTIONS:
        key = "auto"
    if key == "auto":
        win = int(min(kv_pool_tokens_of(combo or {}), 131072))
    else:
        win = KVWINDOW_TOKENS[key]
    # 检索量（2026-11-14 做成维度）：它是「每 chunk 搬多少」，与窗口容量无关。
    #   auto 原先写死 32768，与「32k」档值相同 ⇒ 两档无区别、下拉等于摆设（用户当场指出）。
    #   2026-11-27 补码落地：auto 真正跟随窗口 win//2，上限 65,536（1,024 块）、下限 8,192（128 块）。
    #     120k 池 → 61,440（960 块）  80k 池 → 40,960（640 块）  40k 池 → 20,480（320 块）
    #   依据：52,162 prompt 同条件对照 ret8k=141.1 vs ret32k=230.1（+63%），
    #   说明「每轮多搬」在大 prompt 下占优；win//2 是把这条外推到各池档的推导值。
    #   2026-12-11 五臂召回 + rows 三点对照后背书 34,560（540 页）：rows 0→0.104 /
    #   540→2.127 / 1,920→8.479 ms/轮；召回 N1 在 540/1,920 两档均答对、0 档失败，
    #   N4 resident 对照在 0 档仍答对。auto 的跨池外推逻辑不动，34.5k 作为默认实测档并存。
    _ret = str((combo or {}).get("retrieve", "auto"))
    _ret_tokens = {"8k": 8192, "32k": 32768, "34.5k": 34560, "64k": 65536, "120k": 120000,
                   "122880": 122880}.get(_ret)
    if _ret == "auto":                           # 2026-11-27 补码落地：跟随 win/2
        _ret_tokens = min(65536, max(8192, win // 2))
    elif _ret_tokens is None:                    # 未知值保持旧回退
        _ret_tokens = 32768

    return {
        "NINFER_KV_WINDOW": win,
        "NINFER_TERNARY_KVMEM_SCORE_BUDGET": max(win, 262144),
        "NINFER_KV_RETRIEVE": int(_ret_tokens),
        # 2026-11-15：预算 = min(RETRIEVE, pool * SHARE%)；2026-11-27 起压力区再放宽为
        #   min(RETRIEVE, pool − sink − slack)，slack=0。生产档池 1,800 页 / SHARE 60% ⇒ 非压力 1,080；
        #   压力区 1,800−80 = 1,720。旧 1,920 页的 1,152/1,840、1,280 页的 768/1,200 仅作历史。
        "NINFER_KV_RETRIEVE_SHARE": 60,
    }


def launch_env_view(profile=None, combo=None):
    """启动器实际注入的 env 视图（预览与 env_for_launch 同源，不显示裸 KV_ENV 模板）。"""
    env = env_for_launch(profile=profile, combo=combo)
    keys = []

    def _add(names):
        for name in names:
            if name not in keys:
                keys.append(name)

    _add(KV_ENV.keys())
    if profile:
        _add(PRESET_ENV.get(profile, {}).keys())
    if combo:
        _add(_kvwindow_env(combo).keys())
        _add(["NINFER_C7_LAZY_POOL_BLOCKS"])
        _add(ASYNC_OPTIONS.get(combo.get("async", "on"), ASYNC_OPTIONS["on"])[1].keys())
        if combo.get("async", "on") != "off":
            _add(ASYNC_DEPTH_OPTIONS.get(combo.get("asyncdepth", DEFAULTS["asyncdepth"]),
                                         ASYNC_DEPTH_OPTIONS[DEFAULTS["asyncdepth"]])[1].keys())
    return [(k, env[k]) for k in keys if k in env]


def env_for_launch(exe=None, profile=None, combo=None):
    """profile = 预设名（可选）：把 PRESET_ENV 里该档专属的环境变量一并合入（2026-10-12）。
    combo = 当前 GUI 组合（可选，2026-10-17）：把"环境变量类维度"（异步页流水 A/B 开关）合入；
    未传时行为与以前完全一致（向后兼容）。"""
    env = dict(os.environ)
    env.update(KV_ENV)
    if profile:
        env.update(PRESET_ENV.get(profile, {}))
    if combo:
        # 2026-11-14：KV 工作窗口三件套（window / score_budget / retrieve）
        env.update({k: str(v) for k, v in _kvwindow_env(combo).items()})
        # 2026-11-22 刀5：压力门按"物理池页数"判（不是 selector budget）。页 = 64 token。
        try:
            _pool_pages = int(kv_pool_tokens_of(combo)) // 64
            if _pool_pages > 0:
                env["NINFER_C7_LAZY_POOL_BLOCKS"] = str(_pool_pages)
        except Exception:
            env.pop("NINFER_C7_LAZY_POOL_BLOCKS", None)   # 解析失败 ⇒ 不设，引擎 fail-closed 退回旧版
        env.update(ASYNC_OPTIONS.get(combo.get("async", "on"), ASYNC_OPTIONS["on"])[1])
        # 2026-10-19：异步深度（几批在飞）独立注入；combo 后于 PRESET_ENV ⇒ 覆盖预设写死的 DEPTH，
        # 以 GUI 用户显式选择为准。开关关（同步回退）时深度由引擎视为无效（不删，保留选择态）。
        if combo.get("async", "on") != "off":
            env.update(ASYNC_DEPTH_OPTIONS.get(combo.get("asyncdepth", "2"), ASYNC_DEPTH_OPTIONS["2"])[1])
    # P0b (2026-10-09): PATH 必须同时含 exe 所在目录 **与 engine\ 根目录**。
    #   理由：自编件在 engine\self-built-20261008\，但它**动态依赖 cublas64_13.dll**
    #   （实测：全文件搜索 1.27GB exe 命中 "cublas64_13"），而该 DLL **只在 engine\ 根**
    #   （自编子目录只有 cudart64_13）。只加 dirname(exe) 时，自编件会回退到系统 PATH 的
    #   cublas —— 实测本机系统 PATH 首个命中 = J:\Bonsai\landing\cuda-13.3\bin\x64
    #   （**前序已封存线的目录**），版本 6.14.11.1360 ≠ 打包版 6.14.11.1351
    #   -> 结果不确定、且隐式依赖外部线。加入 ENGINE_DIR 后固定用打包版（确定性 + 自包含）。
    _parts, _seen, _uniq = [os.path.dirname(exe or ENGINE_SELF), ENGINE_DIR, DLL_DIR], set(), []
    for _p in _parts:
        if _p and _p not in _seen:
            _seen.add(_p)
            _uniq.append(_p)
    env["PATH"] = os.pathsep.join(_uniq) + os.pathsep + env.get("PATH", "")
    return env


# ---------------------------------------------------------------
# 组合持久化
# ---------------------------------------------------------------
def load_profiles():
    """读取命名组合。损坏时**留痕不静默**（照老项目 D5：避免“一次崩溃后组合无声消失”），原文件不改动。"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                if data:
                    return data
                print(f"[profiles] 尚无命名组合（{{}}）——使用内置预设；原文件未改动。")
                return dict(PRESET_PROFILES)
            print(f"[profiles] 格式异常（不是 dict，{CONFIG_FILE}）——回退内置预设；原文件未改动，可手工修复。")
        except Exception as e:
            print(f"[profiles] 读取失败（{CONFIG_FILE}）：{e}")
            print("[profiles] 已回退内置预设；原文件未改动，可手工修复。")
    return dict(PRESET_PROFILES)


def save_profiles(profiles):
    """原子写：先写临时文件 + fsync，再 os.replace（照老项目 D5），避免崩溃/断电把全部组合写坏或写空。"""
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profiles, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, CONFIG_FILE)


# ---------------------------------------------------------------
# 探测：S0 环境自检 / S2 就绪自测（全部只读）
# ---------------------------------------------------------------
def env_check():
    lines = []
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=20)
        lines.append("GPU: " + (r.stdout.strip() or r.stderr.strip()))
    except Exception as e:
        lines.append("GPU: 探测失败 " + str(e))
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ninfer-serve*", "/FO", "CSV", "/NH"],
                           capture_output=True, text=True, timeout=20)
        out = r.stdout.strip()
        lines.append("ninfer-serve 进程: " + (out if out else "(无)"))
        # 2026-10-18 整改（整改 #0064）：进程名同形冒充事故（下午 sym 废件绿灯冒充生产件）
        # ⇒ 明示"进程名分辨不了件"，权威源=起服日志/CB 当轮报备，不替用户脑补成"生产件在跑"。
        lines.append("  ⚠ 进程名无法分辨具体装载件（生产件/sym 实验件同名）；"
                     "实际件以起服日志（logs\\test_*.log 首行 VARIANT/命令行）或 CodeBuddy 当轮报备为准")
    except Exception as e:
        lines.append("ninfer-serve 进程: 探测失败 " + str(e))
    return lines


def readiness_test(port=PORT_DEFAULT, model_id=None):
    """S2：/v1/models + 真发一条请求。返回 [ (标题, 结果, 摘要) ]。

    model_id（2026-11-14 修 A5）：调用方应传当前选择档的 id（MODEL_IDS[selection["model"]]）。
      不传时退回 DEFAULTS 主力档的 id——绝不再硬编码不属于 model_ids.json 的名字。
    """
    res = []
    base = f"http://127.0.0.1:{port}"
    # 1) /v1/models
    try:
        with urllib.request.urlopen(base + "/v1/models", timeout=15) as r:
            body = r.read().decode("utf-8", "replace")
            res.append(("GET /v1/models", str(r.status), body[:400]))
    except Exception as e:
        res.append(("GET /v1/models", "ERR", str(e)))
    # 2) 真发请求（判活必须真发；max_tokens 取安全小值）
    # 2026-11-14 修 A5（TELE 审核 §十一）：原先硬编码 "qwen3.8-27b"，而 model_ids.json
    #   四个真源 id 里根本没有这个名字 ⇒ 就绪自测永远 404、自检信号永久失真。
    #   这正是"单一真源"方案里唯一漏网的地方：起服走 MODEL_IDS，自测却不走。
    #   DEFAULTS["model"] 对应的 id 就是默认模型档，与起服命令保持一致。
    _probe_model = model_id or MODEL_IDS.get(str(DEFAULTS["model"])) \
        or next(iter(MODEL_IDS.values()), "swift")
    payload = json.dumps({
        "model": _probe_model,
        "messages": [{"role": "user", "content": "用一句话回答：1+1 等于几？"}],
        "max_tokens": 64, "temperature": 0,
    }).encode("utf-8")
    req = urllib.request.Request(base + "/v1/chat/completions", data=payload,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            j = json.loads(r.read().decode("utf-8", "replace"))
            ch = (j.get("choices") or [{}])[0]
            content = (ch.get("message") or {}).get("content", "")
            fin = ch.get("finish_reason", "?")
            res.append(("POST /v1/chat/completions", str(r.status),
                        f"finish_reason={fin}\ncontent={content[:300]}"))
    except Exception as e:
        res.append(("POST /v1/chat/completions", "ERR", str(e)))
    return res


# ---------------------------------------------------------------
# 悬停提示
# ---------------------------------------------------------------
class ToolTip:
    def __init__(self, widget, text):
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _show(self, _e=None):
        if not self.text or self.tip is not None:
            return
        try:
            self.tip = tk.Toplevel(self.widget)
        except Exception:
            return
        try:
            self.tip.wm_overrideredirect(True)
            self.tip.attributes("-topmost", True)
        except Exception:
            pass
        try:
            tk.Label(self.tip, text=self.text, bg="#ffffe4", fg="#222",
                     font=("Microsoft YaHei UI", 9), wraplength=340, justify="left",
                     padx=8, pady=6).pack()
            x, y = self.widget.winfo_rootx(), self.widget.winfo_rooty()
            self.tip.wm_geometry(f"+{x+24}+{y+self.widget.winfo_height()+6}")
        except Exception:
            pass

    def _hide(self, _e=None):
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None


# ---------------------------------------------------------------
# 图形界面
# ---------------------------------------------------------------
class LauncherApp:
    def _install_exception_hook(self):
        """§12 第 8 条：接管 Tk 的 report_callback_exception。

        Tkinter 会把回调里的未捕获异常交给 report_callback_exception，
        默认实现只 print 到 stderr —— 而启动器用 pythonw 运行、没有控制台，
        等于全部丢弃（2026-11-14 场景预设联动失效就是这么被藏了几轮）。
        这里改为：落盘 logs/launcher_errors.log + 状态栏可见 + stderr 兜底。
        """
        import datetime
        import traceback

        def _hook(exc_type, exc_val, exc_tb):
            tb = "".join(traceback.format_exception(exc_type, exc_val, exc_tb))
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            path = os.path.join(ROOT, "logs", "launcher_errors.log")
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "a", encoding="utf-8") as f:
                    f.write("\n===== %s =====\n%s\n" % (ts, tb))
            except Exception:
                pass
            # 状态栏（不弹窗，避免打断操作流）；__init__ 早期 status 还不存在，故用 hasattr
            try:
                if hasattr(self, "status"):
                    self.status.config(
                        text="回调异常：%s: %s（详见 logs\\launcher_errors.log）"
                             % (exc_type.__name__, str(exc_val)[:120]),
                        fg="#a33a3a")
            except Exception:
                pass
            try:
                print(tb, file=sys.stderr)
            except Exception:
                pass

        self.root.report_callback_exception = _hook

    def __init__(self, root):
        self.root = root
        self.root.title("Ninfer-KVMem-Async · 启动器")   # 2026-10-17: 正式库名（原为 Coder390 · NInfer 启动器）
        self._install_exception_hook()   # §12.8：先装钩子，后续任何回调抛异常都能落盘
        self.root.geometry("1180x820")
        self.root.minsize(1020, 740)
        self.bg, self.fg = "#f4f8ff", "#1a3a6b"
        self.root.configure(bg=self.bg)

        self.profiles = load_profiles()
        self.selection = dict(DEFAULTS)
        # ★默认模型 = SWIFT（2026-10-14 用户令）；参数默认 = PRESET ② 生产档（2026-12-09）。
        try:
            _b = MODEL_BUNDLES.get("swift") or {}
            for _k in ("kv", "kvcap", "graph", "vision"):
                if _k in _b and _k in DIMENSIONS_MAP and _b[_k] in DIMENSIONS_MAP[_k]:
                    self.selection[_k] = _b[_k]
            if "swift" in MODEL_OPTIONS:
                self.selection["model"] = "swift"
            self._bundle_model = "swift"
        except Exception as _exc:
            print("[bundle] 默认档套用失败（回退 DEFAULTS）：" + str(_exc))
        self.var = {}
        self._label2key = {}
        # 2026-11-14：面板渲染自检。面板不是遍历 DIMENSIONS，而是按各分区手工元组逐个 row() 构造，
        #   只加 DIMENSIONS 不加元组 ⇒ 数据层有、界面层没有（kvwindow 与 §226 的 async 同族）。
        #   这里登记每个真正渲染出来的 key，构造结束后与 DIM_TABLE 对账，缺项直接报出来。
        self._panel_keys = set()
        self.port_var = tk.StringVar(value=str(PORT_DEFAULT))
        self.logmode_var = tk.StringVar(value="精简")
        # P0b (2026-10-09): 默认引擎 = 「自编·现役」；2026-10-13 起默认取登记册里 status=基线 的条目。
        #   理由：self-built 含 Design C（thinking stop 强制进 answer），官方件无 -> 行为路径不同，
        #   混用会污染对照；且 self-built 是本线现役（交接文档指定、两个 start-coder390*.bat 已用）。
        self.engine_registry = load_engine_registry()
        self.engine_var = tk.StringVar(value=registry_default_display(self.engine_registry))
        # 投机档两级联动：类型 + K 值（照老项目；初值由 DEFAULTS["spec"] 解析）
        _d = DEFAULTS["spec"]
        if _d == "k0":
            _st, _sk = "无", ""
        elif _d.startswith("k"):
            _st, _sk = "MTP", _d[1:]
        else:
            _st, _sk = "DFlash2", _d[1:]
        self.var_spec_type = tk.StringVar(value=_st)
        self.var_spec_k = tk.StringVar(value=_sk)
        self._build_widgets()
        self._refresh()
        self._lock_combobox_wheel(self.root)   # 2026-10-31 用户令：滚轮不再改下拉选中值（防误选）

    def _lock_combobox_wheel(self, widget):
        """递归给所有 Combobox 绑滚轮拦截：滚轮不改选中项（2026-10-31 用户令，滚轮常误选）。"""
        try:
            for child in widget.winfo_children():
                self._lock_combobox_wheel(child)
        except Exception:
            pass
        if isinstance(widget, ttk.Combobox):
            widget.bind("<MouseWheel>", lambda e: "break")
            widget.bind("<Button-4>", lambda e: "break")
            widget.bind("<Button-5>", lambda e: "break")

    def _build_widgets(self):
        main = tk.Frame(self.root, bg=self.bg)
        main.pack(fill="both", expand=True, padx=14, pady=12)

        # ---- 头部（正式库名）----
        tk.Label(main, text="Ninfer-KVMem-Async · 启动器", font=("Microsoft YaHei UI", 16, "bold"),
                 bg=self.bg, fg="#1b4d8a").pack(anchor="w")
        tk.Label(main, text="Ninfer-KVMem-Async · Qwen3.8-27B 三模型双头件 · KVMem 环 · 异步页流水 · RTX 5080 sm_120",
                 font=("Microsoft YaHei UI", 9), bg=self.bg, fg="#5a6b8a").pack(anchor="w", pady=(0, 8))

        # ---- 工具栏：端口 / 日志 / 引擎 ----
        bar = tk.Frame(main, bg=self.bg)
        bar.pack(fill="x", pady=(0, 10))
        tk.Label(bar, text="端口", bg=self.bg, fg="#2b3a6b",
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        self.port_entry = ttk.Entry(bar, textvariable=self.port_var, width=8, font=("Microsoft YaHei UI", 9))
        self.port_entry.pack(side="left", padx=(4, 14))
        ToolTip(self.port_entry, "引擎服务端口（官方默认 8094）。")
        tk.Label(bar, text="日志文件", bg=self.bg, fg="#2b3a6b",
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        self.logmode_cb = ttk.Combobox(bar, state="readonly", width=6, textvariable=self.logmode_var,
                                       values=["精简", "全部"], font=("Microsoft YaHei UI", 9))
        self.logmode_cb.pack(side="left", padx=(4, 14))
        ToolTip(self.logmode_cb, "日志文件详尽度：精简=分级采样（心跳/打分行只进 .gz，明文留错误与生命周期行）；全部=明文全量、不生成 .gz。窗口始终精简显示，避免刷屏。")
        tk.Label(bar, text="引擎", bg=self.bg, fg="#2b3a6b",
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        self.engine_cb = ttk.Combobox(bar, state="readonly", width=46, textvariable=self.engine_var,
                                      values=[engine_display(e) for e in self.engine_registry],
                                      font=("Microsoft YaHei UI", 9))
        self.engine_cb.pack(side="left", padx=(4, 0), fill="x", expand=True)
        self.engine_cb.bind("<<ComboboxSelected>>", self._on_engine_select)
        ToolTip(self.engine_cb, "引擎下拉（谁在跑）：★★★现役=DDBBB3E8（2026-12-26，D 修复：KV 打分范围改请求自身历史 N_self）｜已归档/候选按标签区分。换引擎=换二进制；参数与模型档独立。")

        # ---- 主体：左参数 / 右预览 ----
        body = tk.Frame(main, bg=self.bg)
        body.pack(fill="both", expand=True)

        left_outer = tk.Frame(body, bg=self.bg, width=560)
        left_outer.pack(side="left", fill="y", padx=(0, 14))
        left_outer.pack_propagate(False)
        canvas = tk.Canvas(left_outer, bg=self.bg, highlightthickness=0, width=540)
        scroll = ttk.Scrollbar(left_outer, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=self.bg)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", lambda ev: canvas.yview_scroll(-1 * (ev.delta // 120), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        # 维度表（asyncdepth 已在 DIMENSIONS；async 仍是顶部星窗的特殊项）
        DIM_LABEL = {k: l for k, l, _t in DIMENSIONS}
        DIM_LABEL["async"] = "异步页流水(A/B)"
        DIM_TABLE = {k: t for k, _l, t in DIMENSIONS}
        DIM_TABLE["async"] = ASYNC_OPTIONS

        # 控件统一宽度 = 最长选项名 + 2（保证下拉收起时也看得全）
        _all = []
        for _t in DIM_TABLE.values():
            _all += [lbl for (lbl, _a) in _t.values()]
        CBW = min(52, max(30, max(len(x) for x in _all) + 2))

        def section(title, tip=""):
            f = ttk.LabelFrame(inner, text=title)
            f.pack(fill="x", pady=(0, 8), padx=2)
            if tip:
                ToolTip(f, tip)
            return f

        def row(parent, key):
            """标签在左（固定宽度）、下拉在右（统一宽度）——不会截断。"""
            table = DIM_TABLE[key]
            self._panel_keys.add(key)   # 2026-11-14：登记已渲染项，供构造后自检对账
            self._label2key[key] = {lbl: val for val, (lbl, _a) in table.items()}
            self.var[key] = tk.StringVar(value=table[self.selection.get(key, DEFAULTS[key])][0])
            fr = tk.Frame(parent, bg=self.bg)
            fr.pack(fill="x", padx=8, pady=3)
            tk.Label(fr, text=DIM_LABEL[key], bg=self.bg, fg="#2b3a6b", width=16, anchor="w",
                     font=("Microsoft YaHei UI", 9)).pack(side="left")
            cb = ttk.Combobox(fr, state="readonly", width=CBW, textvariable=self.var[key],
                              font=("Microsoft YaHei UI", 9))
            cb["values"] = list(self._label2key[key].keys())
            cb.bind("<<ComboboxSelected>>", lambda _e: self._on_change())
            cb.pack(side="left", padx=(6, 0))
            if DIM_TIPS.get(key):
                ToolTip(cb, DIM_TIPS[key])
            return cb

        # 异步页流水（A/B 开关 + 在飞深度）
        star = ttk.LabelFrame(inner, text="★ 异步页流水（A/B 开关 + 在飞深度）")
        star.pack(fill="x", pady=(0, 10), padx=2)
        row(star, "async")
        row(star, "asyncdepth")
        tk.Label(star, text="开=异步（搬运与计算重叠，默认）；关=同步批回退（OFF 对照臂）。深度=同时 in-flight 的 demote 批数（关时无效）。"
                            "实测：单发超池 r=1.13（打平）、深轮重载 r=0.801（净收益成立，最深段≈2×）；"
                            "浅载三档 2批 187.1 > 同步 183.6 > 1批 182.6；深载分档（3/4 批）未实测，保守默认 2。"
                            "改档需重启 serve；A/B 只切这两项。",
                 bg=self.bg, fg="#8a6b3a", font=("Microsoft YaHei UI", 8),
                 wraplength=500, justify="left").pack(anchor="w", padx=8, pady=(0, 6))

        # 场景预设
        pf = section("场景预设（6 个甜点 + 1 个实验档 · 3 模型 × 2 投机头）",
                    "**场景预设 = 参数档**（模型/池/KV精度/投机头等运行参数），与顶部工具栏的**引擎下拉相互独立**——"
                    "引擎决定\"跑哪个二进制\"，场景决定\"用什么参数跑\"；两个下拉任意组合。\n"
                    "**六档依据 2026-11-14 六臂同口径基准**（512-token prompt / 四类负载 / 每格 3 次 / cache 0 / "
                    "核显通道 / graph64+arith），括号里是 struct（代码/JSON）负载的 decode：\n"
                    "① SWIFT+DFlash2 d5 @80k = 196.7（**同池速度基线**）；② SWIFT+MTP k3 @115.2k = 161.4（**★默认生产**，224K 十二码 12/12）；\n"
                    "③ GSQ+DFlash2 d5 @80k = 183.7；④ GSQ+MTP k3 @120k = 141.6；\n"
                    "⑤ Coder390+MTP k3 @84k（实机口径）；⑥ Coder390+DFlash2 d5 @40,960 = 140.6。\n"
                    "**同一模型的两个头是取舍不是升级**：DFlash2 多占 1.38 GiB，池少 30–50%，但同池快 20–35%。\n"
                    "其余参数请在下方维度区自行设置。")
        self.preset_var = tk.StringVar()
        self.preset_cb = ttk.Combobox(pf, state="readonly", textvariable=self.preset_var,
                                      width=CBW, values=list(PRESET_PROFILES.keys()),
                                      font=("Microsoft YaHei UI", 9))
        self.preset_cb.bind("<<ComboboxSelected>>", self._apply_preset)
        self.preset_cb.pack(anchor="w", padx=8, pady=6)

        # 分区：显示通道（2026-11-08 用户令：独显/核显切换开关；先定通道再调 KV 池）
        fc = section("显示通道（独显 / 核显 · 先定通道再调 KV 池）")
        row(fc, "channel")
        tk.Label(fc, text="通道不是引擎旗标——引擎改不了系统显示输出，这里只做「检测 + 按通道限制池 + 超限报警」。"
                          "auto = 读 nvidia-smi 判断（引擎须已停）；igpu = 显示器接核显，桌面/浏览器全在核显，"
                          "5080 整块留给引擎（实测 used ~55-60 MiB，推荐）；dgpu = 显示器接独显，桌面占 ~1.1 GiB，池只能开小。"
                          "实测同件同参数 65,536 池：引擎内 free 927.0 MiB(iGPU) vs 640.5 MiB(dGPU)。"
                          "切换通道本身要在 Windows 显示设置 / NVIDIA 控制面板里做。",
                 bg=self.bg, fg="#8a6b3a", font=("Microsoft YaHei UI", 8),
                 wraplength=500, justify="left").pack(anchor="w", padx=8, pady=(0, 6))
        # 分区：模型与推理规格
        f1 = section("模型与推理规格")
        for k in ("model", "spec", "adaptivemtp", "think", "tb", "maxout", "sample", "preserve", "conc"):
            if k == "spec":
                fr = tk.Frame(f1, bg=self.bg); fr.pack(fill="x", padx=8, pady=3)
                tk.Label(fr, text=DIM_LABEL["spec"], bg=self.bg, fg="#2b3a6b", width=16, anchor="w",
                         font=("Microsoft YaHei UI", 9)).pack(side="left")
                self._panel_keys.add("spec")   # spec 走自定义控件（类型 + K 两级），不经过 row()
                self._label2key["spec"] = {lbl: val for val, (lbl, _a) in SPEC_OPTIONS.items()}
                self.var["spec"] = tk.StringVar(value=SPEC_OPTIONS[self.selection.get("spec", DEFAULTS["spec"])][0])
                self.combo_spec_type = ttk.Combobox(fr, state="readonly", width=10,
                                                    textvariable=self.var_spec_type, font=("Microsoft YaHei UI", 9))
                self.combo_spec_type["values"] = ["无", "MTP", "DFlash2"]
                self.combo_spec_type.bind("<<ComboboxSelected>>", self._on_spec_change)
                self.combo_spec_type.pack(side="left", padx=(6, 4))
                self.combo_spec_k = ttk.Combobox(fr, state="readonly", width=6,
                                                 textvariable=self.var_spec_k, font=("Microsoft YaHei UI", 9))
                self.combo_spec_k.bind("<<ComboboxSelected>>", self._on_spec_change)
                self.combo_spec_k.pack(side="left")
                ToolTip(self.combo_spec_type, DIM_TIPS.get("spec", ""))
                self._update_spec_k_range()
            else:
                row(f1, k)

        # 分区：KV 与显存
        f2 = section("KV 与显存")
        # 2026-11-14：kvwindow 必须在此元组里才会渲染到面板——此前只加了 DIMENSIONS，
        #   面板靠这份手工清单逐行构造（不是遍历 DIMENSIONS），漏加即"数据层有、界面层没有"。
        for k in ("kv", "ctx", "kvcap", "kvwindow", "retrieve", "privcont", "hostkv", "graph", "arith", "vision", "fp16state"):
            row(f2, k)

        # 分区：长前缀锚（2026-11-06 用户令：开关 + 大小 + 动态 TIP）
        fa = section("长前缀锚（PrivateLongAnchor · 按 KV 池推荐）")
        row(fa, "anchor")
        row(fa, "anchorsize")
        self.anchor_tip_obj = ToolTip(fa, "")
        tk.Label(fa, text="锚让下一轮少做 prefill；换算与推荐值见右侧信息区，鼠标悬停本区看完整计算。",
                 bg=self.bg, fg="#8a6b3a", font=("Microsoft YaHei UI", 8),
                 wraplength=500, justify="left").pack(anchor="w", padx=8, pady=(0, 6))

        # 分区：仪器与稳定性
        f3 = section("仪器与稳定性")
        for k in ("reqlog", "hemostat", "prefill"):
            row(f3, k)

        # 2026-11-14：面板渲染自检占位——具体对账放到 self.status 建好之后（见下）
        self._panel_render_check_pending = True

        # ---- 右侧：预览 + 状态 + 操作 ----
        right = tk.Frame(body, bg=self.bg)
        right.pack(side="right", fill="both", expand=True)

        tk.Label(right, text="启动命令预览（env = 实际注入）", bg=self.bg, fg="#9b8c5a",
                 font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(0, 2))
        self.cmd_box = tk.Text(right, height=14, width=64, wrap="word", bg="white", fg="#1a1a1a",
                               bd=1, relief="solid", font=("Consolas", 9))
        self.cmd_box.pack(fill="both", expand=True)
        self.cmd_box.configure(state="disabled")

        self.vram = tk.Label(right, text="", bg=self.bg, fg="#2b3a6b",
                             font=("Microsoft YaHei UI", 9, "bold"),
                             justify="left", anchor="w", wraplength=430)
        self.vram.pack(anchor="w", pady=(8, 0))

        self.vram_host = tk.Label(right, text="", bg=self.bg, fg="#2b3a6b",
                                  font=("Microsoft YaHei UI", 9, "bold"),
                                  justify="left", anchor="w", wraplength=430)
        self.vram_host.pack(anchor="w", pady=(2, 0))

        self.anchor_info = tk.Label(right, text="", bg="#eef4ff", fg="#2b3a6b",
                                   font=("Microsoft YaHei UI", 9),
                                   justify="left", anchor="w", wraplength=430,
                                   bd=1, relief="solid", padx=6, pady=4)
        self.anchor_info.pack(anchor="w", fill="x", pady=(8, 0))

        self.status = tk.Label(right, text="", bg=self.bg, fg="#4a6b4a",
                               font=("Microsoft YaHei UI", 9), justify="left", anchor="w", wraplength=430)
        self.status.pack(anchor="w", pady=(6, 0))

        # 2026-11-14：面板渲染自检（放在 status 建好之后，否则状态栏那步会被异常吞掉）。
        #   DIM_TABLE 里每个维度都必须真的落到界面上；缺项时三种信号同时发出：
        #   弹窗 + 状态栏红字 + logs/launcher_errors.log。
        #   针对的正是"只加 DIMENSIONS、忘了加进分区元组 ⇒ 面板静默少一行"。
        if getattr(self, "_panel_render_check_pending", False):
            self._panel_render_check_pending = False
            _miss_render = sorted(set(DIM_TABLE) - self._panel_keys)
            self._panel_render_report = "维度已渲染 %d/%d" % (
                len(self._panel_keys & set(DIM_TABLE)), len(DIM_TABLE))
            if not _miss_render:
                try:
                    self.status.config(text=self._panel_render_report, fg="#4a6b4a")
                except Exception:
                    pass
            if _miss_render:
                _msg = "面板渲染自检失败：以下维度未渲染 -> " + ", ".join(_miss_render)
                try:
                    with io.open(os.path.join(LOG_DIR, "launcher_errors.log"), "a", encoding="utf-8") as _f:
                        _f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), _msg))
                except Exception:
                    pass
                try:
                    self.status.config(text=_msg, fg="#b00020")
                except Exception:
                    pass
                try:
                    messagebox.showwarning("面板渲染自检", _msg)
                except Exception:
                    pass

        btns = tk.Frame(right, bg=self.bg)
        btns.pack(fill="x", pady=(10, 4))
        ttk.Button(btns, text="启 动", command=self._launch, width=14).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text="环境自检", command=self._env_check, width=12).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text="就绪自测", command=self._readiness, width=12).pack(side="left")

        combox = tk.Frame(right, bg=self.bg)
        combox.pack(fill="x", pady=(8, 2))
        tk.Label(combox, text="命名组合:", bg=self.bg, fg="#2b3a6b",
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        self.profile_cb = ttk.Combobox(combox, state="readonly", width=22, values=list(self.profiles.keys()),
                                       font=("Microsoft YaHei UI", 9))
        self.profile_cb.pack(side="left", padx=(6, 0))
        ttk.Button(combox, text="加载", command=self._load_profile, width=8).pack(side="left", padx=6)
        ttk.Button(combox, text="保存当前", command=self._save_profile, width=10).pack(side="left", padx=4)
        ttk.Button(combox, text="删除", command=self._del_profile, width=8).pack(side="left", padx=4)

        tk.Label(right, text="提示：启动后引擎在“新控制台窗口”里运行 —— 关掉那个窗口 = 停服。",
                 bg=self.bg, fg="#8a6b3a", font=("Microsoft YaHei UI", 9), wraplength=430,
                 justify="left").pack(anchor="w", pady=(8, 0))

    # ---- 事件 ----
    def _on_change(self):
        for key, var in self.var.items():
            if key == "spec":
                self.selection["spec"] = self._spec_key_from_ui()
            elif key in self._label2key:
                self.selection[key] = self._label2key[key].get(var.get(), self.selection.get(key))
            else:
                self.selection[key] = var.get()
        self._apply_model_coupling()
        self._refresh()

    def _apply_model_coupling(self):
        """模型/维度联动（表驱动 + 视觉联动）。

        a) 池上限联动（2026-10-10 用户要求）：模型在 MODEL_KVCAP_MAX 表中时，
           池超过上限自动降（同步下拉显示）。实际按通道查 IGPU/DGPU 表；本表只作兜底。
        b) 视觉联动（2026-10-11 用户实测闪退后加入）：开视觉（vision != off）但模型
           容器无 vision 组件（iq4nl / orig）时，自动切到 iq4nlvis（同系嫁接件）——
           否则引擎 "Qwen3.5 config: missing component vision" 启动即拒（闪退循环，
           logs/serve_20261011_0318*.log 四连）。validate 的同名告警保留（防 profile 手改）。
        """
        # 2026-11-08：iq4nl 档已删除（双头件统一后无「无视觉件」可选），
        # 原先「自动切到 iq4nlvis」的分支随之失效并移除；视觉配对改由 validate 告警承担。
        # 挂账 39 已销案（2026-10-11 凌晨）：视觉 + on（无 growth）实测正常，不再强制 legacy
        # （growth 已判死，任何路径不再默认带 --kv-lease-growth）。
        # c) 每模型一套参数（2026-10-14 用户令）：模型变化时一次性套用整套，
        #    之后用户手改单项不被反复覆盖（只在"模型变化"这一拍应用）。
        _model_now = self.selection.get("model", DEFAULTS["model"])
        _bundle = MODEL_BUNDLES.get(_model_now)
        # #79（2026-11-06）：套档被跳过时必须可见。pythonw 无控制台，print 到不了用户，
        # 所以收进列表由 _refresh 显示到状态区——今天 "16384" vs "16k" 就是靠静默 continue 藏住的。
        self._bundle_skipped = []
        if _bundle and getattr(self, "_bundle_model", None) != _model_now:
            self._bundle_model = _model_now
            for _key in ("kv", "kvcap", "graph", "vision", "arith"):
                _val = _bundle.get(_key)
                _table = DIMENSIONS_MAP.get(_key)
                if not _val or not _table or _val not in _table:
                    if _val:
                        self._bundle_skipped.append(
                            "套档跳过 %s=%r（不在选项表）-> 保持 %r"
                            % (_key, _val, self.selection.get(_key)))
                    continue
                self.selection[_key] = _val
                if _key in self.var:
                    self.var[_key].set(_table[_val][0])   # 同步下拉显示
            print("[bundle] " + _model_now + " -> " + str(_bundle))
        # d) DFlash2 联动（2026-11-04 用户令；2026-11-08 起 GSQ/Coder390 也有双头件）：
        #    模型没有 <model>_dflash2 档时选 d* -> spec 自动回 k3；
        #    有该档时套 <model>_dflash2 参数集（换件/换头由 build_command/spec 决定）。
        _spec_now = str(self.selection.get("spec", DEFAULTS["spec"]))
        _model_cur = self.selection.get("model", DEFAULTS["model"])
        # 2026-11-08：q2lynn 的双头件已含 DFlash2 头（同日 graft），故不再按模型名硬拦，
        # 改为「该模型是否有 <model>_dflash2 档」判断 —— 有就放行并套档，没有才回退 MTP。
        _df_bundle_key = _model_cur + "_dflash2"
        # 2026-11-15 用户令（闪退追因）：模型选了 **MTP 档** 而 spec 停在 d* 时，spec 必须回 k3。
        #   缺陷实景：模型=swift（MTP 档 kvcap 120k）+ spec=d5
        #     -> swift_dflash2 存在 -> 旧逻辑放行 -> 套 kvcap 80k + --spec dflash2（weights 12.3 GiB）
        #     -> reserve 3.61 GiB > avail 3.29 GiB -> FATAL 闪退（serve_20261115_1325/1327 两连）
        #   判据：用户选的模型 bundle 本身不是 _dflash2 档，就说明意图是 MTP。
        # 2026-12-26 修（用户报「选预设① SWIFT D5 选项没变/参数错」）：GUI 的 model 档从不带
        #   "_dflash2" 后缀（swift_dflash2 等不是 MODEL_OPTIONS 的 key，只由 spec=d* 联动），
        #   旧判据恒真 ⇒ 任何 d* 都被打回 k3，预设①③⑥（DFlash2）全部失效。
        #   现改为：仅当 spec 不是「本拍显式选中」（预设/两级下拉事件）时才打回 k3；
        #   显式选 DFlash2 走下面的 elif 分支套 <model>_dflash2 档。
        _base_is_mtp = (_model_cur in MODEL_BUNDLES) and not _model_cur.endswith("_dflash2")
        _spec_explicit = getattr(self, "_spec_explicit_keep", None)
        if _spec_now.startswith("d") and _base_is_mtp and _spec_now != _spec_explicit:
            self.selection["spec"] = "k3"
            if hasattr(self, "_apply_spec_to_ui"):
                self._apply_spec_to_ui("k3")     # 同步两级 spec 下拉显示
            print("[coupling] %s 是 MTP 档 -> spec 由 %s 回 MTP K=3" % (_model_cur, _spec_now))
            _spec_now = "k3"
        elif _spec_now.startswith("d") and _df_bundle_key not in MODEL_BUNDLES:
            self.selection["spec"] = "k3"
            if hasattr(self, "_apply_spec_to_ui"):
                self._apply_spec_to_ui("k3")     # 同步两级 spec 下拉显示
            print("[coupling] %s 无 DFlash2 头 -> spec 回 MTP K=3" % _model_cur)
        elif _spec_now.startswith("d"):
            _want = _df_bundle_key
            if getattr(self, "_spec_bundle_key", None) != _want:
                self._spec_bundle_key = _want
                _sb = MODEL_BUNDLES.get(_want)
                if _sb:
                    for _key in ("kv", "kvcap", "graph", "vision", "arith"):
                        _val = _sb.get(_key)
                        _table = DIMENSIONS_MAP.get(_key)
                        if not _val or not _table or _val not in _table:
                            if _val:
                                self._bundle_skipped.append(
                                    "套档跳过 %s=%r（%s 档，不在选项表）-> 保持 %r"
                                    % (_key, _val, _want, self.selection.get(_key)))
                            continue
                        self.selection[_key] = _val
                        if _key in self.var:
                            self.var[_key].set(_table[_val][0])   # 同步下拉显示
                    print("[bundle] spec=" + _spec_now + " -> " + _want + " " + str(_sb))
        # 2026-11-14 修 A6（TELE 审核 §十一）：原查 MODEL_KVCAP_MAX，该表只有 q2lynn/swift，
        #   gsq 取到 None 直接 return ⇒ gsq 档换模型时完全没有强制降池。
        #   （注：超限"告警"走 validate()，它查的是 IGPU/DGPU 两张表，那两张**已含
        #     gsq / gsq_dflash2**，所以 TELE 说的"告警也没有"不成立——缺的只是强制降池。）
        #   现在改为按当前通道取表，与 validate() 同源；通道判定不出时用 DGPU（保守）表。
        #   这样新增模型只要进了 IGPU/DGPU 表就自动获得降池保护，不必再维护第三张表。
        _cap_model_now = str(self.selection.get("model", DEFAULTS["model"]))
        _cap_spec_now = str(self.selection.get("spec", DEFAULTS["spec"]))
        _cap_key = _cap_model_now + "_dflash2" if _cap_spec_now.startswith("d") else _cap_model_now
        _cap_chan = resolve_channel(self.selection)
        # 2026-12-12 修（用户令『精校复核』·起服起错根因）：引擎在跑时 detect_display_channel()
        #   按设计返回 unknown（有引擎占 15GiB 读不出干净基线），旧逻辑把一切非 igpu 都当
        #   DGPU 保守表 => 预设②生产档 115.2k 被静默钳到 96k（--kv-capacity 98304 /
        #   POOL_BLOCKS 1536），预设标签仍显示② —— 双状态漂移（§12.8 同族，无可见断言）。
        #   现政策：通道未知时【不钳制】，保持用户所选档；超限风险交给 validate() 的
        #   通道护栏可见告警（"无法判断当前显示通道…请显式声明"）。
        if _cap_chan not in ("igpu", "dgpu"):
            return
        _cap_tbl = MODEL_KVCAP_MAX_IGPU if _cap_chan == "igpu" else MODEL_KVCAP_MAX_DGPU
        cap = _cap_tbl.get(_cap_key) or _cap_tbl.get(_cap_model_now) or MODEL_KVCAP_MAX.get(_cap_model_now)
        # 2026-11-18 增补（用户批准 方案A · 条件化放宽）：cstep3 臂实测 swift_dflash2 + arith=on
        #   + 窗口>=池（ring 生效）时 110,592 池稳定起服并完成 120K 超池填充（logs/test_cstep3.log）。
        #   仅这一组合抬到 110,592；其余通道/开关继续用 51,200 贴边帽，不做全局放松。
        _kvwin_key = str(self.selection.get("kvwindow", "auto"))
        _kvwin_tok = (kv_pool_tokens_of(self.selection) if _kvwin_key == "auto"
                      else KVWINDOW_TOKENS.get(_kvwin_key, 0))
        if (_cap_key == "swift_dflash2" and str(self.selection.get("arith", DEFAULTS["arith"])) == "on"
                and _kvwin_tok >= 110592):
            cap = max(int(cap or 0), 110592)
        if not cap:
            return
        # 2026-11-06 修（用户当场指出）：强制降池只在「模型切换」那一拍做一次。
        # 原实现每次 _on_change 都跑 —— 用户手选 100k/102400 做上限实验会被立刻拉回，
        # 且回写的是裸数字（98304）而非档位键（"96k"），下拉显示与 selection 不同步。
        # 现在：换模型时若超限降一次；之后手选任意档不干预，超限由 validate() 告警。
        if getattr(self, "_cap_model", None) == _cap_key:
            return
        self._cap_model = _cap_key
        _cur_tok = kvcap_tokens_of(self.selection)
        if _cur_tok is not None and _cur_tok > int(cap):
            _fit_key = None
            for _k, _v in KVCAP_OPTIONS.items():
                if _v[1][1] == str(cap):
                    _fit_key = _k
                    break
            self.selection["kvcap"] = _fit_key or str(cap)
            if "kvcap" in self.var and _fit_key:
                self.var["kvcap"].set(KVCAP_OPTIONS[_fit_key][0])      # 同步下拉显示
            # 2026-12-12（§12.8 可见断言令）：钳制必须让用户看得见，不许只改内部状态
            _clamp_msg = ("⚠ 显示通道=%s：池 %s 超该通道实测上限 %s，已强制降为 %s（%s）"
                          % (_cap_chan, "{:,}".format(_cur_tok), "{:,}".format(int(cap)),
                             _fit_key, KVCAP_OPTIONS[_fit_key][0] if _fit_key else "自定义值"))
            try:
                self.status.config(text=_clamp_msg, fg="#8a5a2a")
            except Exception:
                pass
            print("[coupling] " + _clamp_msg)

    # ---- 投机档两级联动（照老项目）----
    def _update_spec_k_range(self):
        """按类型更新 K 下拉范围（无 / MTP:1-15 / DFlash2:1-15）。"""
        t = self.var_spec_type.get()
        if t == "无":
            self.combo_spec_k["values"] = []
            self.combo_spec_k.set("")
            self.combo_spec_k.config(state="disabled")
        elif t == "MTP":
            self.combo_spec_k["values"] = [str(i) for i in range(1, 16)]   # 2026-10-31 用户令：MTP K 上限由 5 开到 15
            self.combo_spec_k.config(state="readonly")
        else:  # DFlash2
            self.combo_spec_k["values"] = [str(i) for i in range(1, 16)]
            self.combo_spec_k.config(state="readonly")
        cur = self.var_spec_k.get()
        if cur not in self.combo_spec_k["values"]:
            self.var_spec_k.set(self.combo_spec_k["values"][0] if self.combo_spec_k["values"] else "")

    def _on_spec_change(self, event=None):
        self._update_spec_k_range()
        self.selection["spec"] = self._spec_key_from_ui()
        # 2026-11-06 修 BUG（SWIFT+DFlash2 启动即 FATAL）：
        # 投机类型切换会换模型件（MTP 头 vs DFlash2 头），而两件的显存账完全不同
        # （11.91 GiB vs 13.29 GiB）。此前只改 spec 键、不套 MODEL_BUNDLES 档，
        # 于是 DFlash2 件仍带 MTP 的 --kv-capacity 65536 + graph 192 起服 ⇒
        # "requested Engine runtime reservation requires 2764170240 bytes, but only
        #  2458910720 bytes available"（logs\serve_20261106_074534/074603.log）。
        # 必须走模型联动，让 swift_dflash2 档（kvcap=16384）生效。
        # 2026-12-26：两级下拉显式选中 DFlash2 时，允许 d* 通过 _base_is_mtp 判据（见该处注释）。
        self._spec_explicit_keep = self.selection["spec"]
        try:
            self._apply_model_coupling()
        finally:
            self._spec_explicit_keep = None
        self._refresh()

    def _spec_key_from_ui(self):
        """由类型+K 生成 spec 内部键（k0 / k1..k5 / d1..d15）。"""
        typ = self.var_spec_type.get()
        k = self.var_spec_k.get()
        if typ == "无":
            return "k0"
        if typ == "MTP":
            return f"k{k}" if k.isdigit() and 1 <= int(k) <= 15 else "k3"    # 2026-10-31：K 范围 1..15，越界回退定稿 k3
        if typ == "DFlash2":
            # 越界回退必须是 DFlash2 甜点；不能引用 DEFAULTS["spec"]（2026-12-09 起默认是 MTP k3）。
            return f"d{k}" if k.isdigit() and 1 <= int(k) <= 15 else "d5"
        return "k0"

    def _apply_spec_to_ui(self, val):
        """把 spec 内部键反设到两级下拉（供 场景预设/加载组合 共用）。"""
        if val == "k0":
            self.var_spec_type.set("无"); self.var_spec_k.set("")
        elif val.startswith("k"):
            self.var_spec_type.set("MTP"); self.var_spec_k.set(val[1:])
        elif val.startswith("d"):
            self.var_spec_type.set("DFlash2"); self.var_spec_k.set(val[1:])
        self._update_spec_k_range()

    def _apply_preset(self, _e=None):
        """场景预设一键套用（源 = 内置 PRESET_PROFILES）。

        2026-11-14 修（用户报「选什么都永远是 SWIFT，左边选项与最终命令不联动」）：
          原实现 `opts = next(d[2] for d in DIMENSIONS if d[0] == key)` 对 `async` 抛 StopIteration
          —— 因为 async 不在 DIMENSIONS（它在顶部星窗单独一行，DIM_TABLE 在面板构建时补入 ASYNC_OPTIONS）。
          而预设字典里 `**{"async": "on"}` 排在**末尾**，于是：
            channel/model/spec/kvcap… 已逐个 self.var[key].set()（下拉显示确实变了）
            → 到 async 时抛异常 → 循环中断 → 末尾的 self._on_change() 不执行
            → self.selection 仍是 DEFAULTS → build_command(self.selection, …) 永远拿默认值（swift）
          pythonw 无控制台，异常被静默丢弃，表现为「下拉变了、命令没变」。

        另一处加固：循环内**直接写 self.selection[key] = val**，不再依赖 _on_change 的
          label→key 反查兜底（反查在标签不匹配时会静默回退旧值）。
        """
        try:
            self._apply_preset_impl()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.status.config(
                text="应用预设失败：%s: %s（详见 logs\\launcher_errors.log）"
                     % (type(exc).__name__, str(exc)[:120]),
                fg="#a33a3a")

    def _apply_preset_impl(self):
        name = self.preset_var.get()
        preset = PRESET_PROFILES.get(name) or {}
        # 用与 row() 相同的口径建表：DIMENSIONS + async 补位（DIM_TABLE 是面板局部变量，此处重建）
        _dt = {d[0]: d[2] for d in DIMENSIONS}
        _dt["async"] = ASYNC_OPTIONS
        applied, skipped = [], []
        for key, val in preset.items():
            opts = _dt.get(key)
            if not opts:
                skipped.append(f"{key}（无选项表）")
                continue
            if val not in opts:
                skipped.append(f"{key}={val}（不在选项表）")
                continue
            if key == "spec":
                self._apply_spec_to_ui(val)
            else:
                self.var[key].set(opts[val][0])
            self.selection[key] = val          # 内部值同步写，不依赖反查
            applied.append(key)
        # 2026-12-26 修（用户报预设① SWIFT D5 不生效）：预设是显式选型，spec 不许被
        #   _base_is_mtp 判据打回 k3；同时清空两段 bundle 缓存，让 <model> / <model>_dflash2
        #   档按预设重新套一遍（各预设的 kv/kvcap/graph/vision/arith 与对应 bundle 逐项相同）。
        self._spec_explicit_keep = preset.get("spec")
        self._bundle_model = None
        self._spec_bundle_key = None
        try:
            self._on_change()
        finally:
            self._spec_explicit_keep = None
        _tip = f"已应用场景预设「{name}」（{len(applied)} 项）"
        if skipped:
            _tip += " · 跳过：" + "、".join(skipped[:3])
        self.status.config(text=_tip, fg="#4a6b4a" if not skipped else "#8a5a2a")

    def _engine_path(self):
        want = self.engine_var.get()
        for entry in self.engine_registry:
            if engine_display(entry) == want:
                return entry.get("path") or ENGINE_SELF
        return ENGINE_SELF      # 2026-10-10: 回退改为自编现役（原为官方件，与"统一 self-built"的裁决矛盾）

    def _current_engine_entry(self):
        want = self.engine_var.get()
        for entry in self.engine_registry:
            if engine_display(entry) == want:
                return entry
        return self.engine_registry[0] if self.engine_registry else None

    def _env_profile_name(self):
        """env 配对名（2026-10-13 夜修）：预设优先，退回命名组合名。"""
        return self.preset_var.get() or self.profile_cb.get() or ""

    def _on_engine_select(self, _e=None):
        """2026-10-13 夜（用户令）：引擎条目带 preset 字段 = 选中即自动套用（参数 + env 一键复现）。
        2026-10-19 整理：状态行展示选中件的实况（时间/大小），下拉只留短标签。"""
        entry = self._current_engine_entry() or {}
        preset_name = entry.get("preset") or ""
        if preset_name and preset_name in PRESET_PROFILES:
            self.preset_var.set(preset_name)
            self._apply_preset()
            self.status.config(text=f"已随引擎条目套用预设「{preset_name}」（参数 + env 一键复现）", fg="#4a6b4a")
        _fact = ""
        _path = entry.get("path") or ""
        if _path and os.path.exists(_path):
            try:
                _st = os.stat(_path)
                _fact = " ｜ 件实况 {0} {1:.2f}GB".format(
                    time.strftime("%m-%d %H:%M", time.localtime(_st.st_mtime)), _st.st_size / (1024 ** 3))
            except OSError:
                _fact = " ｜ 件状态未知"
        elif _path:
            _fact = " ｜ ⚠件已不存在"
        self.status.config(text=("引擎：" + entry.get("label", "?") + "（" + (entry.get("status") or "候选") + "）"
                                 + (_fact if _fact else " ｜ 路径未填")), fg="#2b3a6b")
        self._refresh()

    def _reload_engine_values(self, select_label=None):
        self.engine_cb["values"] = [engine_display(e) for e in self.engine_registry]
        if select_label is not None:
            self.engine_var.set(select_label)
        self._refresh()

    def _edit_engine_entry(self):
        entry = self._current_engine_entry()
        if entry is None:
            return
        top = tk.Toplevel(self)
        top.title("引擎标注 — " + entry.get("label", ""))
        top.configure(bg=self.bg)
        top.transient(self)
        top.grab_set()
        tk.Label(top, text="显示名", bg=self.bg, fg="#2b3a6b").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        label_var = tk.StringVar(value=entry.get("label", ""))
        ttk.Entry(top, textvariable=label_var, width=52).grid(row=0, column=1, padx=8, pady=4)
        tk.Label(top, text="路径", bg=self.bg, fg="#2b3a6b").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        path_var = tk.StringVar(value=entry.get("path", ""))
        ttk.Entry(top, textvariable=path_var, width=52).grid(row=1, column=1, padx=8, pady=4)
        tk.Label(top, text="标注（/ 分隔）", bg=self.bg, fg="#2b3a6b").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        tags_var = tk.StringVar(value="/".join(entry.get("tags") or []))
        ttk.Entry(top, textvariable=tags_var, width=52).grid(row=2, column=1, padx=8, pady=4)
        tk.Label(top, text="说明", bg=self.bg, fg="#2b3a6b").grid(row=3, column=0, sticky="nw", padx=8, pady=4)
        note_box = tk.Text(top, width=52, height=5, wrap="word")
        note_box.insert("1.0", entry.get("note", ""))
        note_box.grid(row=3, column=1, padx=8, pady=4)
        tk.Label(top, text="状态", bg=self.bg, fg="#2b3a6b").grid(row=4, column=0, sticky="w", padx=8, pady=4)
        status_var = tk.StringVar(value=entry.get("status", "候选"))
        ttk.Combobox(top, state="readonly", textvariable=status_var,
                     values=["基线", "候选", "已归档"], width=12).grid(row=4, column=1, sticky="w", padx=8, pady=4)
        tk.Label(top, text="被谁替代（归档时填）", bg=self.bg, fg="#2b3a6b").grid(row=5, column=0, sticky="w", padx=8, pady=4)
        repl_var = tk.StringVar(value=entry.get("replaced_by", ""))
        ttk.Entry(top, textvariable=repl_var, width=52).grid(row=5, column=1, padx=8, pady=4)

        def _save():
            entry["label"] = label_var.get().strip() or entry.get("label", "?")
            entry["path"] = path_var.get().strip() or entry.get("path", "")
            raw = tags_var.get().replace("、", "/").replace("，", "/").replace(",", "/")
            entry["tags"] = [t.strip() for t in raw.split("/") if t.strip()]
            entry["note"] = note_box.get("1.0", "end").strip()
            entry["status"] = status_var.get()
            entry["replaced_by"] = repl_var.get().strip()
            entry["preset"] = preset_var_d.get().strip()
            save_engine_registry(self.engine_registry)
            top.destroy()
            self._reload_engine_values(select_label=engine_display(entry))
            self.status.config(text="已保存引擎标注：" + engine_display(entry), fg="#4a6b4a")

        tk.Label(top, text="配套预设", bg=self.bg, fg="#2b3a6b").grid(row=6, column=0, sticky="w", padx=8, pady=4)
        preset_var_d = tk.StringVar(value=entry.get("preset", ""))
        ttk.Combobox(top, state="readonly", textvariable=preset_var_d, width=50,
                     values=[""] + list(PRESET_PROFILES.keys())).grid(row=6, column=1, padx=8, pady=4)
        btns = tk.Frame(top, bg=self.bg)
        btns.grid(row=7, column=0, columnspan=2, pady=8)
        ttk.Button(btns, text="保存", width=10, command=_save).pack(side="left", padx=6)
        ttk.Button(btns, text="取消", width=10, command=top.destroy).pack(side="left", padx=6)

    def _add_engine_entry(self):
        name = simpledialog.askstring("登记引擎", "显示名（如 H2_xxx_日期）：", parent=self)
        if not name:
            return
        path = simpledialog.askstring("登记引擎", "exe 路径：",
                                      initialvalue=self._engine_path(), parent=self)
        if not path:
            return
        entry = {"label": name.strip(), "path": path.strip(), "tags": [], "note": "",
                 "status": "候选", "added": time.strftime("%Y-%m-%d"), "replaced_by": "", "preset": ""}
        self.engine_registry.append(entry)
        save_engine_registry(self.engine_registry)
        self._reload_engine_values(select_label=engine_display(entry))
        self.status.config(text="已登记引擎条目：" + name, fg="#4a6b4a")

    def _refresh(self):
        self.selection = {k: self.selection.get(k, DEFAULTS[k]) for k in DEFAULTS}
        exe, argv = build_command(self.selection, self._port(), self._engine_path())
        _env_profile = self._env_profile_name() if hasattr(self, "preset_var") else ""
        envs = " ".join(f"{k}={v}" for k, v in launch_env_view(_env_profile, self.selection))
        text = f"[env  {envs}]\n\n{exe}\n  " + "\n  ".join(argv)
        self.cmd_box.configure(state="normal")
        self.cmd_box.delete("1.0", "end")
        self.cmd_box.insert("1.0", text)
        self.cmd_box.configure(state="disabled")
        # 显存账：每次选择变更即重算（vram_account 自带 nvidia-smi 5 秒缓存，不会拖慢 GUI）
        try:
            dev_txt, host_txt, vcolor = vram_account(self.selection)
        except Exception as _e:          # 账算失败也绝不让 GUI 崩（老项目 D8 精神）
            dev_txt, host_txt, vcolor = "显存：计算失败（%s）" % _e, "", "#b07a20"
        self.vram.config(text=dev_txt, fg=vcolor)
        self.vram_host.config(text=host_txt, fg=vcolor)
        # 2026-11-06：锚推荐计算提示（换池档/开关/大小即重算）
        try:
            _ai = anchor_info_text(self.selection)
        except Exception as _ae:      # 不因提示计算失败拖垮 GUI
            _ai = "长前缀锚：推荐计算失败（%s）" % _ae
        self.anchor_info.config(text=_ai)
        try:
            self.anchor_tip_obj.text = anchor_tip_text(self.selection)
        except Exception:
            pass
        warns = validate(self.selection, self._engine_path())
        # #79：把「套档被跳过」并入状态区（pythonw 无控制台，print 用户看不见）
        _skipped = getattr(self, "_bundle_skipped", None) or []
        if _skipped:
            warns = list(warns) + ["⚠ " + s for s in _skipped]
        if warns:
            self.status.config(text="⚠ " + "\n⚠ ".join(warns), fg="#b07a20")
        else:
            self.status.config(text="✓ 配置合法，可启动", fg="#4a6b4a")

    def _port(self):
        try:
            return int(self.port_var.get().strip() or PORT_DEFAULT)
        except Exception:
            return PORT_DEFAULT

    # ---- 异步执行小工具（避免 GUI 卡死）----
    def _run_async(self, fn, on_done):
        q = queue.Queue()

        def worker():
            try:
                q.put(("ok", fn()))
            except Exception as e:
                q.put(("err", str(e)))

        threading.Thread(target=worker, daemon=True).start()

        def poll():
            try:
                kind, val = q.get_nowait()
            except queue.Empty:
                self.root.after(300, poll)
                return
            on_done(kind, val)

        self.root.after(300, poll)

    def _show_lines(self, title, lines):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=self.bg)
        win.geometry("760x420")
        t = tk.Text(win, wrap="word", bg="white", fg="#1a1a1a", font=("Consolas", 9))
        t.pack(fill="both", expand=True, padx=10, pady=10)
        t.insert("1.0", lines)
        t.configure(state="disabled")

    def _env_check(self):
        self.status.config(text="环境自检中…", fg="#2b3a6b")
        self._run_async(env_check, lambda k, v: self._show_lines(
            "环境自检（S0 只读）", "\n".join(v) if k == "ok" else "探测失败: " + v))

    def _readiness(self):
        self.status.config(text="就绪自测中…（首次请求可能较慢）", fg="#2b3a6b")

        def done(kind, val):
            if kind != "ok":
                self.status.config(text="自测失败: " + val, fg="#b03030")
                return
            lines = []
            ok = True
            for name, code,摘要 in val:
                lines.append(f"[{code}] {name}\n    {摘要}\n")
                if code == "ERR":
                    ok = False
            self._show_lines("就绪自测（S2）", "\n".join(lines))
            self.status.config(text=("✓ 就绪自测完成" if ok else "⚠ 就绪自测有问题（见弹窗）"),
                               fg=("#4a6b4a" if ok else "#b03030"))

        # 2026-11-14 修 A5：把当前档的 model-id 传下去（否则选 gsq/coder390 时自测必 404）
        _mid = MODEL_IDS.get(str(self.selection.get("model", DEFAULTS["model"])))
        self._run_async(lambda: readiness_test(self._port(), _mid), done)

    # ---- 启动 ----
    def _run_start_guard(self, exe, argv, env_map, reason):
        """2026-12-12 接门助手：调 scripts\\start_guard.ps1 对照起服契约。
        返回 (exit_code, 输出原文)。exit 0=通过（写台账）；2=与契约不同且无理由（未写台账）；
        其他=门异常。fail-closed：调用异常一律按门异常处理（返回 1）。"""
        import json as _json
        _ps1 = os.path.join(ROOT, "scripts", "start_guard.ps1")
        _arr = "@('" + "','".join(str(a).replace("'", "''") for a in argv) + "')"
        _cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                "& '%s' -Tag 'launcher' -Exe '%s' -CliArgs %s -EnvJson '%s' %s; exit [int]$LASTEXITCODE"
                % (_ps1, str(exe).replace("'", "''"), _arr,
                   _json.dumps(env_map, ensure_ascii=False).replace("'", "''"),
                   ("-DiffReason '" + reason.replace("'", "''") + "'") if reason else ""))
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                "-Command", _cmd],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120, cwd=ROOT,
                               creationflags=_CREATE_NO_WINDOW)
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        except Exception as e:
            return 1, ("start_guard 调用失败（fail-closed，不起服）：%r" % (e,))

    # ---- 2026-12-14（预设重新标定）：起服前后自检 --------------------------
    def _existing_engines(self):
        """返回正在运行的 ninfer-serve.exe PID 列表（换档前冲突检测用）。"""
        try:
            r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ninfer-serve.exe", "/NH",
                                "/FO", "CSV"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=15,
                               creationflags=0x08000000)
        except Exception:
            return []
        pids = []
        for line in (r.stdout or "").splitlines():
            parts = [p.strip().strip('"') for p in line.split('","')]
            if parts and parts[0].lower() == "ninfer-serve.exe":
                try:
                    pids.append(int(parts[1]))
                except (IndexError, ValueError):
                    pass
        return pids

    def _stop_engines(self, pids):
        """终止旧引擎进程树并等端口释放（最多 20s）；返回是否已全部退出。"""
        for pid in pids:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, text=True, errors="replace",
                           creationflags=0x08000000)
        deadline = time.time() + 20
        while time.time() < deadline:
            if not self._existing_engines():
                return True
            time.sleep(1)
        return not self._existing_engines()

    def _watch_readiness(self, proc, logfile):
        """起服后盯日志/进程，把 READY / FATAL / 退出写进状态栏。
        根因：此前启动器起完即撒手，成功失败都靠用户自己看控制台。"""
        def _run():
            t0 = time.time()
            verdict, detail = None, ""
            while time.time() - t0 < 240:
                time.sleep(1)
                txt = ""
                try:
                    txt = io.open(logfile, "r", encoding="utf-8", errors="replace").read()
                except Exception:
                    pass
                if "listening on http" in txt:
                    verdict = "READY"
                    break
                if "FATAL" in txt:
                    verdict = "FATAL"
                    for line in txt.splitlines():
                        if "FATAL" in line:
                            detail = line.strip()[:180]
                    break
                if proc.poll() is not None:
                    verdict, detail = "EXIT", "tee 退出码 %s" % proc.returncode
                    break
            dt = time.time() - t0
            if verdict == "READY":
                self.status.config(text="已就绪：listening on :%d（%.0fs）｜日志：%s"
                                   % (self._port(), dt, logfile), fg="#4a6b4a")
            elif verdict == "FATAL":
                self.status.config(text="起服失败（FATAL）：%s｜日志：%s"
                                   % (detail or "见日志", logfile), fg="#a33a3a")
            elif verdict == "EXIT":
                self.status.config(text="起服进程退出（%s）｜日志：%s" % (detail, logfile),
                                   fg="#a33a3a")
            else:
                self.status.config(text="240s 未见 listening（可能仍在加载）｜日志：%s"
                                   % logfile, fg="#8a5a2a")
        import threading
        threading.Thread(target=_run, daemon=True).start()

    def _launch(self):
        warns = validate(self.selection, self._engine_path())
        hard = [w for w in warns if "未找到" in w or "非 ASCII" in w]
        if hard:
            messagebox.showerror("无法启动", "\n".join(hard))
            return
        exe, argv = build_command(self.selection, self._port(), self._engine_path())
        # 2026-12-14：换档前冲突检测（实测：旧引擎在跑时，新实例永远到不了 listening）
        _running = self._existing_engines()
        if _running:
            if not messagebox.askyesno(
                    "已有引擎在运行",
                    "检测到 %d 个 ninfer-serve 正在运行（PID: %s）。\n\n"
                    "同一端口只能有一个引擎；不先停止旧引擎，新档起不来。\n"
                    "是否停止旧引擎并继续启动？"
                    % (len(_running), ", ".join(str(p) for p in _running))):
                self.status.config(text="已取消：旧引擎仍在运行（起新档前请先停旧引擎）",
                                   fg="#8a5a2a")
                return
            if not self._stop_engines(_running):
                messagebox.showerror("停止旧引擎失败",
                                     "旧引擎在 20s 内未退出，请手动关窗后重试。")
                return
            self.status.config(text="已停止旧引擎：%s"
                               % ", ".join(str(p) for p in _running), fg="#8a5a2a")
        if not messagebox.askyesno("启动确认", f"确认启动 serve？\n\n{exe}\n\n端口: {self._port()}\n\n"
                                               f"（会在新控制台窗口运行；关窗 = 停服）"):
            return
        try:
            CREATE_NEW_CONSOLE = 0x00000010
            logfile = os.path.join(LOG_DIR, "serve_" + time.strftime("%Y%m%d_%H%M%S") + ".log")
            env_profile = self._env_profile_name()   # 2026-10-13 夜修：预设优先（原传命名组合 -> PRESET_ENV 永不命中）
            env = env_for_launch(exe, env_profile, self.selection)
            # 2026-11-28 修（第二版）：下拉"日志"只管**落盘文件**的详尽度。
            #   窗口恒精简——全量会把 SELECT/心跳刷满，窗口不可读（用户实机反馈"像闪电"）。
            #   文件：全部=明文全量且不生成 .gz；精简=分级采样（心跳只进 .gz）。
            #   两个变量分属不同层：SERVE_TEE_MODE=窗口（serve_tee.py:255），
            #   SERVE_TEE_LOG_MODE=文件（serve_tee.py:260，缺省 slim）。
            env["SERVE_TEE_MODE"] = "slim"
            env["SERVE_TEE_LOG_MODE"] = "full" if self.logmode_var.get() == "全部" else "slim"
            # 2026-12-12（用户令『接门』）：launcher 起服与 engine_ctl 同过 scripts\start_guard.ps1
            #   一道契约门（§13 起服契约，此前 launcher 路径未覆盖）。exit 2 = 与契约不同且无理由
            #   -> 弹差异表，取消即不起服；继续则必须填差异原因（写台账）。其他非零 = 门异常，不起服。
            _guard_env = {k: v for k, v in env.items()
                          if k.startswith("NINFER_") or k == "SERVE_TEE_LOG_MODE"}
            _g_rc, _g_out = self._run_start_guard(exe, argv, _guard_env, "")
            if _g_rc == 2:
                from tkinter import simpledialog
                _pick = messagebox.askyesno(
                    "契约门：与契约不同（%s）" % "差异见下",
                    _g_out + "\n\n—— 继续起服 = 是（下一步必填差异原因，写入起服台账）\n"
                             "—— 取消 = 否（不起服，建议核对场景预设/维度后重试）")
                if not _pick:
                    self.status.config(text="契约门拦截：未起服（与契约不同，请核对②生产档/维度选择）",
                                       fg="#a33a3a")
                    return
                _reason = simpledialog.askstring(
                    "差异原因（必填，写入起服台账）",
                    "本次起服与契约不同的原因（例如：刻意选 98.3k 档做对照）：",
                    parent=self.root)
                if not _reason or not _reason.strip():
                    self.status.config(text="契约门拦截：未起服（差异原因为空）", fg="#a33a3a")
                    return
                _g_rc, _g_out = self._run_start_guard(exe, argv, _guard_env, _reason.strip())
                if _g_rc != 0:
                    messagebox.showerror("契约门（填写理由后仍未通过）", _g_out)
                    return
                self.status.config(text="契约门：带差异理由放行（理由已入起服台账）", fg="#8a5a2a")
            elif _g_rc != 0:
                messagebox.showerror("契约门异常（exit=%d）——未起服" % _g_rc, _g_out)
                return
            proc = subprocess.Popen([PYTHON_EXE, TEE_SCRIPT, logfile, exe] + argv,
                                    env=env, cwd=ROOT,
                                    creationflags=CREATE_NEW_CONSOLE)
            # T-WINDOW 台账（2026-10-19 补）：audit_windows.py 要求所有 spawn 的 pid 链可查
            #   （进程树根记 tee pid；其下出现的 ninfer-serve 子进程也各记一条）。
            #   启动器在窗口纪律法（2026-10-17）之前独立存在、从不落台账 ⇒ 用户每次用它起服
            #   都会撞 gate 的"无记录进程"——这里补登记，根治结构性缺口。
            import threading
            threading.Thread(target=self._record_spawn_ledger, args=(proc.pid, exe), daemon=True).start()
            self._watch_readiness(proc, logfile)   # 2026-12-14：起服后就绪/失败监视
            applied_env = len(PRESET_ENV.get(env_profile, {}) or {})
            env_note = ("　[env 配对：%s（%d 项）]" % (env_profile, applied_env)) if applied_env else ""
            _arm = ASYNC_OPTIONS.get(self.selection.get("async", "on"), ASYNC_OPTIONS["on"])[0]
            _logmode_txt = ("全量：明文逐行全量、无 .gz"
                            if self.logmode_var.get() == "全部"
                            else "采样：明文只留关键行，心跳走 .gz（gz 仍是全量）")
            self.status.config(text="✓ 已启动（控制台窗口 + 日志落盘）—— 关窗即停；首次见 calibrating routes 请勿杀\n"
                             "[A/B 臂: " + _arm + "]\n"
                             "   [日志文件：" + _logmode_txt + "]\n"
                                    "   日志：" + logfile + env_note, fg="#4a6b4a")
        except Exception as e:
            messagebox.showerror("启动失败", str(e))

    # ---- spawn 台账（T-WINDOW 纪律，2026-10-19 补） ----
    def _record_spawn_ledger(self, tee_pid, exe):
        r"""tee 起 3 秒后登记：根（tee pid）+ 其下 ninfer-serve 子进程各一条。
        字段对齐 evidence\spawns\ 既有 schema（audit_windows.py L131 只取 pid/ts，写全防其他读者缺字段）。"""
        import time as _time
        _time.sleep(3)
        _dir = os.path.join(ROOT, "evidence", "spawns")
        try:
            os.makedirs(_dir, exist_ok=True)
        except OSError:
            return
        _port = str(self._port())

        def _write(tag, pid, note):
            _ts = _time.strftime("%Y-%m-%d %H:%M:%S")
            _file = os.path.join(_dir, _time.strftime("%Y%m%d_%H%M%S") + "_launcher-%s.json" % tag)
            _rec = {"ts": _ts, "purpose": "launcher-serve", "exe": exe, "pid": pid,
                    "has_window": True, "is_minimized": False, "is_visible": True,
                    "title": "launcher serve @%s" % _port, "verdict": "OK",
                    "enforced_by": "ninfer_launcher.py（T-WINDOW 台账，2026-10-19）", "note": note}
            try:
                with open(_file, "w", encoding="utf-8", newline="\n") as _fh:
                    json.dump(_rec, _fh, ensure_ascii=False, indent=2)
            except OSError:
                pass

        _write("tee", tee_pid, "serve_tee 包装进程（进程树根）")
        # serve 子进程：tee 下出现的 ninfer-serve*（audit 查祖先链≤5 层，子 pid 显式再记一条双保险）
        try:
            _ps_cmd = ("Get-CimInstance Win32_Process -Filter \"ParentProcessId=%d\" | "
                       "Where-Object { $_.Name -like 'ninfer-serve*' } | "
                       "Select-Object -ExpandProperty ProcessId" % tee_pid)
            _out = subprocess.run(["powershell", "-NoProfile", "-Command", _ps_cmd],
                                  capture_output=True, text=True, timeout=15).stdout
            for _line in _out.split():
                if _line.strip().isdigit():
                    _write("serve", int(_line.strip()), "引擎 serve 子进程（tee 之下）")
        except Exception:
            pass

    # ---- 命名组合 ----
    def _load_profile(self):
        """加载命名组合：把 profile 里的**内部值**反查为**显示名**写回下拉（照老项目 _load_profile）。
        旧格式值（spec: dflash2/mtp）经 LEGACY_VALUE_MAP 迁移。"""
        name = self.profile_cb.get()
        if not name or name not in self.profiles:
            self.status.config(text="未选择或找不到组合", fg="#b03030")
            return
        combo = self.profiles[name]
        combo = dict(combo)
        # 旧组合（2026-11 之前保存）没有 kvwindow/retrieve 两个维度：按旧行为补 auto/34.5k，
        # 否则会继承新默认，出现未测组合。2026-12-11 用户批：旧存档同享最佳档（retrieve 34.5k）。
        combo.setdefault("kvwindow", "auto")
        combo.setdefault("retrieve", "34.5k")
        # 2026-11-14 修（与 _apply_preset 同构的第二个副本）：原实现用
        #   next(d[2] for d in DIMENSIONS if d[0] == key) 取表，而 async 不在 DIMENSIONS
        #   （它在顶部星窗单独一行，DIM_TABLE 才是运行时补位）⇒ 抛 StopIteration 中断循环，
        #   末尾 _on_change() 不执行，组合加载完全失效。
        #   而 _save_profile 存的是 dict(self.selection)，selection 必含 async ⇒ 保存过任何组合即必现。
        #   改为与控件构造同口径建表，并在循环内直接写 selection。
        _dt = {d[0]: d[2] for d in DIMENSIONS}
        _dt["async"] = ASYNC_OPTIONS
        applied, skipped = 0, []
        for key, val in combo.items():
            opts = _dt.get(key)
            if not opts:
                skipped.append(f"{key}（无选项表）")
                continue
            val = LEGACY_VALUE_MAP.get((key, val), val)     # 旧值迁移
            if val not in opts:
                skipped.append(f"{key}={val}（不在选项表）")
                continue
            if key == "spec":
                self._apply_spec_to_ui(val)                 # 反设投机档两级下拉
            else:
                self.var[key].set(opts[val][0])             # 内部值 -> 显示名
            self.selection[key] = val                       # 内部值同步写，不依赖反查
            applied += 1
        self._on_change()
        miss = len(combo) - applied
        msg = f"已加载组合 '{name}'（{applied} 项）"
        if miss > 0:
            msg += f"（{miss} 项跳过：" + "、".join(skipped[:3]) + "）"
        self.status.config(text=msg, fg="#4a6b4a" if miss == 0 else "#8a5a2a")

    def _save_profile(self):
        name = simpledialog.askstring("保存组合", "输入组合名称：")
        if not name:
            return
        self.profiles[name] = dict(self.selection)
        save_profiles(self.profiles)
        self.profile_cb["values"] = list(self.profiles.keys())
        self.profile_cb.set(name)
        self.status.config(text=f"已保存组合 '{name}'", fg="#4a6b4a")

    def _del_profile(self):
        name = self.profile_cb.get()
        if not name or name not in self.profiles:
            return
        del self.profiles[name]
        save_profiles(self.profiles)
        self.profile_cb["values"] = list(self.profiles.keys())
        self.profile_cb.set("")


def main():
    root = tk.Tk()
    LauncherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

# ---------------------------------------------------------------
# 未做的扩展项（2026-12-09 现状）：--prefill-cublas / --lookup-ngram / --kv-headroom-mib / --seed 等维度。
# 已实现（勿再当 TODO）：端口可改、日志落盘（serve_tee）、场景预设（①-⑦）、S3 检索证据（日志采集）。
# ---------------------------------------------------------------
