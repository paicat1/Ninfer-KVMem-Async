// kvmem_score_probe -- standalone microbenchmark for kvmem_retrieve_scores_kernel.
//
// The engine's launch translation unit is #included (not copied), so the kernel and the
// launch/validation arithmetic under test are exactly the ones the engine runs. The kernel
// is then called directly with explicit (seg, hg, n_groups): the engine reads those from the
// environment through function-local statics, so they cannot be swept inside one process.
//
// Fidelity gate: one arm calls the engine's own launch_kvmem_retrieve_scores() on the same
// inputs and compares the score arrays with the direct call (single block -> bitwise equal).
//
// score is pre-zeroed before every timed launch; the memset is outside the timed region
// (kvmem_retrieve_launch.h: score is ADDED to, never written).

#include "ops/kvmem/kvmem_retrieve_launch.cu"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include <cuda_runtime.h>

using ninfer::ops::KvMemRetrieveConfig;
using ninfer::ops::KvMemRetrieveDtype;
using ninfer::ops::KvMemRetrieveMask;

namespace {

constexpr int kHeads       = 24;
constexpr int kKvHeads     = 4;
constexpr int kHeadDim     = 256;
constexpr int kLayersTotal = 16;
constexpr int kBlockTokens = 64;
constexpr int kContextTok  = 120000;

bool g_host_kbar = false;

constexpr float kScale = 1.0f / 16.0f; // 1/sqrt(head_dim=256)
constexpr float kHeadW = 1.0f / static_cast<float>(kLayersTotal * kHeads);

void ck(cudaError_t e, const char* what) {
    if (e != cudaSuccess) {
        fprintf(stderr, "FATAL %s: %s\n", what, cudaGetErrorString(e));
        std::exit(2);
    }
}

struct Buf {
    float*   score = nullptr;
    void*    q     = nullptr;
    float*   kbar  = nullptr;
    int32_t* bt    = nullptr;
    int      cap_blocks = 0;
    int      cap_tokens = 0;
};

void ensure(Buf& b, int n_blocks, int tokens) {
    const int cap = n_blocks < 2048 ? 2048 : n_blocks;
    if (b.cap_blocks < cap) {
        if (b.score) cudaFree(b.score);
        if (b.kbar) { if (g_host_kbar) cudaFreeHost(b.kbar); else cudaFree(b.kbar); }
        if (b.bt) cudaFree(b.bt);
        ck(cudaMalloc((void**)&b.score, size_t(cap) * sizeof(float)), "malloc score");
        if (g_host_kbar) { ck(cudaMallocHost((void**)&b.kbar, size_t(cap) * kKvHeads * kHeadDim * sizeof(float)), "hostalloc kbar"); }
        else { ck(cudaMalloc((void**)&b.kbar, size_t(cap) * kKvHeads * kHeadDim * sizeof(float)), "malloc kbar"); }
        ck(cudaMalloc((void**)&b.bt, size_t(cap) * sizeof(int32_t)), "malloc bt");
        b.cap_blocks = cap;
    }
    if (b.cap_tokens < tokens) {
        if (b.q) cudaFree(b.q);
        ck(cudaMalloc(&b.q, size_t(tokens) * kHeads * kHeadDim * sizeof(__nv_bfloat16)), "malloc q");
        b.cap_tokens = tokens;
    }
}

void fill(Buf& b, int n_blocks, int tokens, bool tail) {
    std::vector<__nv_bfloat16> qh(size_t(tokens) * kHeads * kHeadDim);
    for (size_t i = 0; i < qh.size(); ++i) {
        qh[i] = __float2bfloat16(0.05f * static_cast<float>(static_cast<int>(i % 13) - 6));
    }
    ck(cudaMemcpy(b.q, qh.data(), qh.size() * sizeof(__nv_bfloat16), cudaMemcpyHostToDevice), "copy q");

    std::vector<float> kh(size_t(n_blocks) * kKvHeads * kHeadDim);
    for (size_t i = 0; i < kh.size(); ++i) {
        kh[i] = 0.5f + 0.01f * static_cast<float>((i * 37 + 11) % 17);
    }
    ck(cudaMemcpy(b.kbar, kh.data(), kh.size() * sizeof(float), cudaMemcpyDefault), "copy kbar");

    std::vector<int32_t> bh(n_blocks, kBlockTokens);
    if (tail) {
        const int last = kContextTok - kBlockTokens * (n_blocks - 1);
        bh[n_blocks - 1] = std::max(1, std::min(kBlockTokens, last));
    }
    ck(cudaMemcpy(b.bt, bh.data(), bh.size() * sizeof(int32_t), cudaMemcpyHostToDevice), "copy bt");
}

int groups_for(int hg) { return hg > 0 ? (kHeads + hg - 1) / hg : 1; }

void launch_direct(const Buf& b, int n_blocks, int tokens, int seg, int hg, int n_groups,
                   int incl_lo, int incl_hi) {
    const dim3 grid(static_cast<unsigned>(tokens * n_groups));
    const size_t shmem = 2u * sizeof(float) * static_cast<size_t>(kHeads);
    ninfer::ops::detail::kvmem_retrieve_scores_kernel<__nv_bfloat16><<<grid, 256, shmem, 0>>>(
        b.score, static_cast<const __nv_bfloat16*>(b.q), b.kbar, b.bt,
        /*n_layers*/ 1, tokens, kHeads, kKvHeads, kHeadDim,
        /*q_layer_stride*/ tokens, /*q_token_begin*/ 0, n_blocks, /*kbar_layer_stride*/ n_blocks,
        incl_lo, incl_hi, kScale, kHeadW, seg, hg, n_groups);
    ck(cudaGetLastError(), "launch direct");
    ck(cudaDeviceSynchronize(), "sync direct");
}

struct Stat { double med = 0, mn = 0, mx = 0; };

Stat time_direct(Buf& b, int n_blocks, int tokens, int seg, int hg, int reps, bool warmup,
                 int incl_lo, int incl_hi, bool verbose) {
    const int n_groups = groups_for(hg);
    static cudaEvent_t e0 = nullptr, e1 = nullptr;
    static bool created = false;
    if (!created) {
        ck(cudaEventCreate(&e0), "ev0");
        ck(cudaEventCreate(&e1), "ev1");
        created = true;
    }
    for (int w = 0; w < (warmup ? 2 : 0); ++w) {
        ck(cudaMemset(b.score, 0, size_t(n_blocks) * sizeof(float)), "memset warm");
        launch_direct(b, n_blocks, tokens, seg, hg, n_groups, incl_lo, incl_hi);
    }
    std::vector<double> ms;
    ms.reserve(size_t(reps));
    for (int r = 0; r < reps; ++r) {
        ck(cudaMemset(b.score, 0, size_t(n_blocks) * sizeof(float)), "memset");
        ck(cudaEventRecord(e0, 0), "rec0");
        launch_direct(b, n_blocks, tokens, seg, hg, n_groups, incl_lo, incl_hi);
        ck(cudaEventRecord(e1, 0), "rec1");
        ck(cudaEventSynchronize(e1), "syncEv");
        float v = 0.0f;
        ck(cudaEventElapsedTime(&v, e0, e1), "elapsed");
        ms.push_back(static_cast<double>(v));
        if (verbose) printf("U3,%d,%.4f\n", r, v);
    }
    std::sort(ms.begin(), ms.end());
    Stat s;
    s.med = ms[ms.size() / 2];
    s.mn  = ms.front();
    s.mx  = ms.back();
    return s;
}

int fidelity(int n_blocks) {
    Buf b;
    ensure(b, n_blocks, 1);
    fill(b, n_blocks, 1, false);

    KvMemRetrieveConfig cfg{};
    cfg.n_layers          = 1;
    cfg.n_query_tokens    = 1;
    cfg.n_heads           = kHeads;
    cfg.n_kv_heads        = kKvHeads;
    cfg.head_dim          = kHeadDim;
    cfg.n_blocks          = n_blocks;
    cfg.n_layers_total    = kLayersTotal;
    cfg.q_layer_stride    = 1;
    cfg.kbar_layer_stride = n_blocks;
    cfg.q_token_begin     = 0;
    cfg.dtype             = KvMemRetrieveDtype::BF16;

    KvMemRetrieveMask mask{};
    mask.active = false;

    std::vector<float> a(size_t(n_blocks), 0.0f), c(size_t(n_blocks), 0.0f);

    ck(cudaMemset(b.score, 0, size_t(n_blocks) * sizeof(float)), "memset fid a");
    ck(ninfer::ops::detail::launch_kvmem_retrieve_scores(cfg, b.score, b.q, b.kbar, b.bt, kScale, mask, 0),
       "engine launch");
    ck(cudaDeviceSynchronize(), "sync engine");
    ck(cudaMemcpy(a.data(), b.score, size_t(n_blocks) * sizeof(float), cudaMemcpyDeviceToHost), "copy a");

    ck(cudaMemset(b.score, 0, size_t(n_blocks) * sizeof(float)), "memset fid b");
    launch_direct(b, n_blocks, 1, 0, 0, 1, 0, n_blocks);
    ck(cudaMemcpy(c.data(), b.score, size_t(n_blocks) * sizeof(float), cudaMemcpyDeviceToHost), "copy c");

    int diffs = 0;
    double maxabs = 0.0;
    double sum_a = 0.0, sum_c = 0.0;
    for (int i = 0; i < n_blocks; ++i) {
        uint32_t ua = 0, uc = 0;
        std::memcpy(&ua, &a[i], 4);
        std::memcpy(&uc, &c[i], 4);
        if (ua != uc) ++diffs;
        maxabs = std::max(maxabs, std::fabs(double(a[i]) - double(c[i])));
        sum_a += a[i];
        sum_c += c[i];
    }
    printf("FIDELITY,n=%d,blocks_differ=%d,max_abs=%.9g,sum_engine=%.6f,sum_direct=%.6f,expected_sum=1\n",
                n_blocks, diffs, maxabs, sum_a, sum_c);
    return diffs;
}

} // namespace

int main(int argc, char** argv) {
    int  only_n = 0, only_seg = 0, only_hg = 0, only_reps = 0, only_tokens = 0, only_mask = -1;
    bool one = false, verbose_u3 = false;

    for (int i = 1; i < argc; ++i) {
        const char* k = argv[i];
        auto val = [&](int def) { return (i + 1 < argc) ? std::atoi(argv[++i]) : def; };
        if (!std::strcmp(k, "--one"))         one = true;
        else if (!std::strcmp(k, "--n"))      only_n = val(1872);
        else if (!std::strcmp(k, "--seg"))    only_seg = val(0);
        else if (!std::strcmp(k, "--hg"))     only_hg = val(0);
        else if (!std::strcmp(k, "--reps"))   only_reps = val(1);
        else if (!std::strcmp(k, "--tokens")) only_tokens = val(kBlockTokens);
        else if (!std::strcmp(k, "--mask"))   only_mask = val(0);
        else if (!std::strcmp(k, "--host-kbar")) g_host_kbar = true;
        else if (!std::strcmp(k, "--u3"))     { verbose_u3 = true; only_n = 1872; only_seg = 0; only_hg = 0; only_reps = 16; only_tokens = 64; only_mask = 0; }
        else { fprintf(stderr, "unknown arg %s\n", k); return 2; }
    }

    int dev = 0, drv = 0;
    ck(cudaGetDevice(&dev), "get device");
    ck(cudaDriverGetVersion(&drv), "driver ver");
    cudaDeviceProp prop{};
    ck(cudaGetDeviceProperties(&prop, dev), "props");
    printf("INFO,gpu=%s,sm=%d.%d,sm_count=%d,driver=%d\n", prop.name, prop.major, prop.minor,
                prop.multiProcessorCount, drv);

    Buf b;

    if (one) {
        const int n = only_n > 0 ? only_n : 1872;
        const int tokens = only_tokens > 0 ? only_tokens : kBlockTokens;
        const int seg = only_seg;
        const int hg = only_hg;
        const int reps = only_reps > 0 ? only_reps : 1;
        const bool mask_on = only_mask == 1;
        const int lo = mask_on ? std::min(64, n) : 0;
        const int hi = n;
        ensure(b, n, tokens);
        fill(b, n, tokens, false);
        Stat s = time_direct(b, n, tokens, seg, hg, reps, false, lo, hi, verbose_u3);
        printf("RES,%d,%d,%d,%d,%d,%d,%.4f,%.4f,%.4f,%.4f\n", seg, hg, n, tokens,
                    mask_on ? 1 : 0, reps, s.med, s.mn, s.mx,
                    s.med * 1000.0 / (double(tokens) * double(n)));
        return 0;
    }

    printf("# KVPROBE seg,hg,n_blocks,tokens,mask,reps,median_ms,min_ms,max_ms,us_per_token_block\n");

    fidelity(256);
    fidelity(1872);

    const int ns[] = {64, 128, 256, 512, 1024, 1536, 1872, 2048};
    const int big[] = {256, 1024, 1872};

    for (int n : ns) {
        const int reps = (n <= 512) ? 10 : (n <= 1536 ? 5 : 3);
        ensure(b, n, kBlockTokens);
        fill(b, n, kBlockTokens, false);
        bool is_big = false;
        for (int t : big) if (t == n) is_big = true;
        if (is_big) {
            for (int seg = 0; seg <= 2; ++seg) {
                for (int hg : {0, 6}) {
                    Stat s = time_direct(b, n, kBlockTokens, seg, hg, reps, true, 0, n, false);
                    printf("RES,%d,%d,%d,%d,0,%d,%.4f,%.4f,%.4f,%.4f\n", seg, hg, n, kBlockTokens,
                                reps, s.med, s.mn, s.mx, s.med * 1000.0 / (double(kBlockTokens) * n));
                }
            }
        } else {
            Stat s = time_direct(b, n, kBlockTokens, 0, 0, reps, true, 0, n, false);
            printf("RES,0,0,%d,%d,0,%d,%.4f,%.4f,%.4f,%.4f\n", n, kBlockTokens, reps,
                        s.med, s.mn, s.mx, s.med * 1000.0 / (double(kBlockTokens) * n));
        }
    }

    // Sensitivity: band mask active (sink 64 blocks) at the S4 end state.
    {
        const int n = 1872;
        ensure(b, n, kBlockTokens);
        fill(b, n, kBlockTokens, false);
        Stat s = time_direct(b, n, kBlockTokens, 0, 0, 5, true, 64, n, false);
        printf("RES,0,0,%d,%d,1,5,%.4f,%.4f,%.4f,%.4f\n", n, kBlockTokens, s.med, s.mn, s.mx,
                    s.med * 1000.0 / (double(kBlockTokens) * n));
    }

    // U3: 16 identical runs at the S4 end state (first-four-fast check).
    {
        const int n = 1872;
        ensure(b, n, kBlockTokens);
        fill(b, n, kBlockTokens, false);
        time_direct(b, n, kBlockTokens, 0, 0, 16, false, 0, n, true);
    }

    return 0;
}
