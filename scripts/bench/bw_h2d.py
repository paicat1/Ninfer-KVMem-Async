# -*- coding: utf-8 -*-
"""Pinned-memory H2D / D2H bandwidth probe (ctypes cudart, no torch/cupy).

Uses the project's own cudart64_13.dll via ctypes (no torch/cupy needed).
Method: cudaMallocHost (pinned) + cudaMalloc (device) + cudaMemcpyAsync on the null stream,
cudaEvent timing, warmup + N reps, median reported as the primary number.

Usage:
  python -X utf8 bw_h2d.py --mib 512 --reps 10 --warmup 3
"""
import argparse
import ctypes as C
import os
import statistics
import sys

DLL_NAME = 'cudart64_13.dll'
DEFAULT_DLL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'engine', 'self-built-20261008')

rt = None


def load(dll_dir):
    global rt
    c_size_t = C.c_size_t
    rt = C.CDLL(os.path.join(dll_dir, DLL_NAME))
    rt.cudaSetDevice.argtypes = [C.c_int]; rt.cudaSetDevice.restype = C.c_int
    rt.cudaMallocHost.argtypes = [C.POINTER(C.c_void_p), c_size_t]; rt.cudaMallocHost.restype = C.c_int
    rt.cudaMalloc.argtypes = [C.POINTER(C.c_void_p), c_size_t]; rt.cudaMalloc.restype = C.c_int
    rt.cudaFreeHost.argtypes = [C.c_void_p]; rt.cudaFreeHost.restype = C.c_int
    rt.cudaFree.argtypes = [C.c_void_p]; rt.cudaFree.restype = C.c_int
    rt.cudaMemcpyAsync.argtypes = [C.c_void_p, C.c_void_p, c_size_t, C.c_int, C.c_void_p]
    rt.cudaMemcpyAsync.restype = C.c_int
    rt.cudaStreamSynchronize.argtypes = [C.c_void_p]; rt.cudaStreamSynchronize.restype = C.c_int
    rt.cudaEventCreate.argtypes = [C.POINTER(C.c_void_p)]; rt.cudaEventCreate.restype = C.c_int
    rt.cudaEventRecord.argtypes = [C.c_void_p, C.c_void_p]; rt.cudaEventRecord.restype = C.c_int
    rt.cudaEventSynchronize.argtypes = [C.c_void_p]; rt.cudaEventSynchronize.restype = C.c_int
    rt.cudaEventElapsedTime.argtypes = [C.POINTER(C.c_float), C.c_void_p, C.c_void_p]
    rt.cudaEventElapsedTime.restype = C.c_int
    rt.cudaEventDestroy.argtypes = [C.c_void_p]
    rt.cudaGetErrorString.argtypes = [C.c_int]; rt.cudaGetErrorString.restype = C.c_char_p

H2D, D2H = 1, 2


def chk(rc, what):
    if rc != 0:
        raise RuntimeError('%s rc=%d %s' % (what, rc, rt.cudaGetErrorString(rc).decode()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mib', type=int, default=512)
    ap.add_argument('--reps', type=int, default=10)
    ap.add_argument('--warmup', type=int, default=3)
    ap.add_argument('--dll-dir', default=DEFAULT_DLL_DIR,
                    help='directory holding cudart64_13.dll (default: <repo>/engine/self-built-20261008)')
    a = ap.parse_args()
    load(a.dll_dir)

    size = a.mib * 1024 * 1024
    chk(rt.cudaSetDevice(0), 'cudaSetDevice')

    hp = C.c_void_p(); dp = C.c_void_p()
    chk(rt.cudaMallocHost(C.byref(hp), size), 'cudaMallocHost')
    chk(rt.cudaMalloc(C.byref(dp), size), 'cudaMalloc')
    ev0 = C.c_void_p(); ev1 = C.c_void_p()
    chk(rt.cudaEventCreate(C.byref(ev0)), 'cudaEventCreate0')
    chk(rt.cudaEventCreate(C.byref(ev1)), 'cudaEventCreate1')

    def one(kind, label):
        chk(rt.cudaMemcpyAsync(dp if kind == H2D else hp, hp if kind == H2D else dp,
                               size, kind, None), 'memcpyAsync')
        chk(rt.cudaStreamSynchronize(None), 'sync')

    out = {}
    for kind, label in ((H2D, 'H2D'), (D2H, 'D2H')):
        for _ in range(a.warmup):
            one(kind, label)
        ts = []
        for _ in range(a.reps):
            chk(rt.cudaEventRecord(ev0, None), 'record0')
            one(kind, label)
            chk(rt.cudaEventRecord(ev1, None), 'record1')
            chk(rt.cudaEventSynchronize(ev1), 'syncEv')
            ms = C.c_float()
            chk(rt.cudaEventElapsedTime(C.byref(ms), ev0, ev1), 'elapsed')
            ts.append(ms.value)
        gbps = [size / (t / 1000.0) / 1e9 for t in ts]
        out[label] = (ts, gbps)
        print('[bw] %s mib=%d reps=%d  ms_med=%.3f  GB/s_med=%.2f  GB/s_min=%.2f  GB/s_max=%.2f'
              % (label, a.mib, a.reps, statistics.median(ts), statistics.median(gbps),
                 min(gbps), max(gbps)), flush=True)

    rt.cudaEventDestroy(ev0); rt.cudaEventDestroy(ev1)
    rt.cudaFree(dp); rt.cudaFreeHost(hp)
    print('[bw] done')


if __name__ == '__main__':
    sys.exit(main())
