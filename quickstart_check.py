#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""quickstart_check.py — 环境自检（只读，不改任何文件）。

用法（仓库根）:
    python quickstart_check.py

逐项输出 [ OK ] / [WARN] / [FAIL]；存在 FAIL 时退出码 1。
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OK, WARN, FAIL = "[ OK ]", "[WARN]", "[FAIL]"

rows: list[tuple[str, str, str]] = []


def add(status: str, item: str, detail: str) -> None:
    rows.append((status, item, detail))


def has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def check_python() -> None:
    ver = sys.version_info
    if ver >= (3, 10):
        add(OK, "Python", f"{ver.major}.{ver.minor}.{ver.micro} ({sys.executable})")
    else:
        add(FAIL, "Python", f"{ver.major}.{ver.minor} < 3.10")


def check_os() -> None:
    if platform.system() == "Windows":
        add(OK, "系统", f"{platform.system()} {platform.release()}")
    else:
        add(FAIL, "系统", f"{platform.system()}（引擎与构建脚本仅支持 Windows）")


def check_deps() -> None:
    items = (
        ("numpy", "日志/基准脚本"),
        ("colorama", "serve_tee.py 终端着色"),
        ("tkinter", "ninfer_launcher.py GUI（标准库）"),
    )
    for mod, why in items:
        if has_module(mod):
            add(OK, f"依赖 {mod}", why)
        else:
            add(WARN, f"依赖 {mod}", f"缺失（{why}）-> pip install -r requirements.txt")


def check_models() -> None:
    md = ROOT / "models"
    files = sorted(md.glob("*.ninfer")) if md.is_dir() else []
    if not files:
        add(FAIL, "模型件", "models/ 下未找到 *.ninfer（模型不入库，需自备）")
        return
    names = ", ".join(f"{p.name} ({p.stat().st_size / 2**30:.1f} GiB)" for p in files[:3])
    more = f" 等共 {len(files)} 个" if len(files) > 3 else ""
    add(OK, "模型件", f"{names}{more}")


def check_engine() -> None:
    exe = ROOT / "engine" / "self-built-20261008" / "ninfer-serve.exe"
    if exe.is_file():
        add(OK, "引擎件", f"{exe.relative_to(ROOT)} ({exe.stat().st_size / 2**20:.0f} MiB)")
    else:
        add(WARN, "引擎件", "缺 engine/self-built-20261008/ninfer-serve.exe（可自编，或用发布件）")


def check_toolchain() -> None:
    guess = (
        r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat",
    )
    vs = next((p for p in guess if Path(p).is_file()), None)
    add(OK if vs else WARN, "VS2022", vs or "未找到 vcvars64.bat（仅自编引擎时需要）")
    cuda = os.environ.get("CUDA_PATH") or shutil.which("nvcc")
    add(OK if cuda else WARN, "CUDA", str(cuda) or "未发现 CUDA_PATH / nvcc（需 CUDA 13.3）")
    vcpkg = os.environ.get("VCPKG_ROOT") or (r"J:\vcpkg" if Path(r"J:\vcpkg").is_dir() else None)
    add(OK if vcpkg else WARN, "vcpkg", str(vcpkg) or "未发现 VCPKG_ROOT（x64-windows）")


def check_build_inputs() -> None:
    items = (
        ("构建脚本 build/s6_1208a.bat", ROOT / "build" / "s6_1208a.bat"),
        ("引擎源码 engine-src", ROOT / "engine-src" / "src-tree" / "fusion-engine-src"),
    )
    for label, p in items:
        add(OK if p.exists() else WARN, label, "在" if p.exists() else f"缺（{p.relative_to(ROOT)}）")


def check_service() -> None:
    url = "http://127.0.0.1:8094/v1/models"
    try:
        with urllib.request.urlopen(url, timeout=1.5) as r:
            add(OK if r.status == 200 else WARN, "服务 8094", f"GET {url} -> {r.status}")
    except Exception:
        add("--", "服务 8094", "未监听（尚未启动服务时可忽略）")


def main() -> int:
    for fn in (
        check_python,
        check_os,
        check_deps,
        check_models,
        check_engine,
        check_toolchain,
        check_build_inputs,
        check_service,
    ):
        fn()
    for status, item, detail in rows:
        print(f"{status} {item}: {detail}")
    fails = sum(1 for s, _, _ in rows if s == FAIL)
    warns = sum(1 for s, _, _ in rows if s == WARN)
    print(f"\n合计: FAIL={fails} WARN={warns}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
