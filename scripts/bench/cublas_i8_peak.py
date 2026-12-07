# -*- coding: utf-8 -*-
"""Achievable INT8 GEMM throughput on this GPU via cuBLAS (CUBLAS_COMPUTE_32I).

Purpose: an empirical upper bound measured on the same machine, instead of a marketing
'AI TOPS' figure whose precision path is unspecified.

Usage: python -X utf8 cublas_i8_peak.py --n 8192 --reps 20
"""
import argparse
import ctypes as C
import os
import statistics

CUBLAS_NAME = 'cublas64_13.dll'
CUDART_NAME = 'cudart64_13.dll'
DEFAULT_DLL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'engine', 'self-built-20261008')

blas = None
rt = None

CUDA_R_8I = 3
CUDA_R_32I = 10
CUBLAS_COMPUTE_32I = 72
CUBLAS_OP_N = 0
CUBLAS_GEMM_DEFAULT = -1


def load(dll_dir):
    global blas, rt
    blas = C.CDLL(os.path.join(dll_dir, CUBLAS_NAME))
    rt = C.CDLL(os.path.join(dll_dir, CUDART_NAME))
    blas.cublasCreate_v2.argtypes = [C.POINTER(C.c_void_p)]
    blas.cublasDestroy_v2.argtypes = [C.c_void_p]
    blas.cublasGemmEx.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_int,
                                  C.c_void_p, C.c_void_p, C.c_int, C.c_int,
                                  C.c_void_p, C.c_int, C.c_int,
                                  C.c_void_p, C.c_void_p, C.c_int, C.c_int,
                                  C.c_int, C.c_int]
    blas.cublasGetStatusString.argtypes = [C.c_int]
    blas.cublasGetStatusString.restype = C.c_char_p

    rt.cudaMalloc.argtypes = [C.POINTER(C.c_void_p), C.c_size_t]
    rt.cudaFree.argtypes = [C.c_void_p]
    rt.cudaMemset.argtypes = [C.c_void_p, C.c_int, C.c_size_t]
    rt.cudaDeviceSynchronize.argtypes = []
    rt.cudaEventCreate.argtypes = [C.POINTER(C.c_void_p)]
    rt.cudaEventRecord.argtypes = [C.c_void_p, C.c_void_p]
    rt.cudaEventSynchronize.argtypes = [C.c_void_p]
    rt.cudaEventElapsedTime.argtypes = [C.POINTER(C.c_float), C.c_void_p, C.c_void_p]


def chk(st, what):
    if st != 0:
        s = blas.cublasGetStatusString(st)
        raise RuntimeError('%s status=%d %s' % (what, st, s.decode() if s else ''))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=8192)
    ap.add_argument('--reps', type=int, default=20)
    ap.add_argument('--dll-dir', default=DEFAULT_DLL_DIR,
                    help='directory holding cublas64_13.dll and cudart64_13.dll '
                         '(default: <repo>/engine/self-built-20261008)')
    a = ap.parse_args()
    load(a.dll_dir)
    m = n = k = a.n

    h = C.c_void_p()
    chk(blas.cublasCreate_v2(C.byref(h)), 'cublasCreate')
    A = C.c_void_p(); B = C.c_void_p(); Cc = C.c_void_p()
    rt.cudaMalloc(C.byref(A), m * k)
    rt.cudaMalloc(C.byref(B), k * n)
    rt.cudaMalloc(C.byref(Cc), m * n * 4)
    rt.cudaMemset(A, 1, m * k); rt.cudaMemset(B, 1, k * n); rt.cudaMemset(Cc, 0, m * n * 4)
    alpha = C.c_int32(1); beta = C.c_int32(0)

    def one():
        chk(blas.cublasGemmEx(h, CUBLAS_OP_N, CUBLAS_OP_N, m, n, k,
                              C.byref(alpha), A, CUDA_R_8I, m, B, CUDA_R_8I, k,
                              C.byref(beta), Cc, CUDA_R_32I, m,
                              CUBLAS_COMPUTE_32I, CUBLAS_GEMM_DEFAULT), 'cublasGemmEx')
        rt.cudaDeviceSynchronize()

    for _ in range(3):
        one()
    e0 = C.c_void_p(); e1 = C.c_void_p()
    rt.cudaEventCreate(C.byref(e0)); rt.cudaEventCreate(C.byref(e1))
    ts = []
    for _ in range(a.reps):
        rt.cudaEventRecord(e0, None)
        one()
        rt.cudaEventRecord(e1, None)
        rt.cudaEventSynchronize(e1)
        ms = C.c_float()
        rt.cudaEventElapsedTime(C.byref(ms), e0, e1)
        ts.append(ms.value)

    ops = 2.0 * m * n * k
    tops = [ops / (t / 1000.0) / 1e12 for t in ts]
    print('[cublas-i8] n=%d reps=%d  ms_med=%.3f  TOPS_med=%.1f  TOPS_min=%.1f  TOPS_max=%.1f'
          % (a.n, a.reps, statistics.median(ts), statistics.median(tops), min(tops), max(tops)))
    rt.cudaFree(A); rt.cudaFree(B); rt.cudaFree(Cc); blas.cublasDestroy_v2(h)


if __name__ == '__main__':
    main()
