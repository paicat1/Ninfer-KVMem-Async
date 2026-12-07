// mmq_tiles: relative-latency + cross-J equivalence bench for the IQ3_S matrix kernel.
// Scope: relative tile latency and cross-J bitwise equality ONLY (not absolute numeric correctness).
//
// Two correctness requirements for this bench:
//   (1) Per-J launch config must be re-queried for THAT J: ggml_cuda_mmq_get_config(type,J,false,cc)
//       gives I/threads/shared/stream_k, then row_tiles/column_tiles/tiles/blocks/fixup are recomputed
//       with the same formulas as select_matrix_launch. Overwriting cfg.J only and keeping the
//       heuristic geometry makes grid/shared mismatch (wrong or out-of-bounds writes).
//   (2) Activation plane must follow the engine formula:
//       columns*(k/128)*sizeof(block_q8_1_mmq) + 128*sizeof(block_q8_1_mmq).
//       Sizing it as bytes=columns*(k/128)*36 treats "sz=36 ints per block" as 36 bytes
//       => one quarter of the required size, guaranteed out-of-bounds reads.
//       The 16-byte header of each block is filled with 8x half(1.0) (finite positive under the
//       D4 / DS4 / D2S6 interpretations); qs[128] gets a deterministic int8 pattern.
//       A zeroed plane would make every output zero and turn the cross-J bitwise comparison
//       into an empty check.
//
// NOTE: this file must stay ASCII-only. nvcc parses it under the OEM code page (936); a UTF-8
// Chinese comment can end with byte 0x5C, which becomes a line continuation and swallows code.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdarg>
#include <cmath>
#include <algorithm>
#include <vector>
#include <stdexcept>

#include <cuda_runtime.h>

#include "ggml_bridge_internal.cuh"
#include "ggml_bridge_mmq.cuh"

// ---- bench-local shims (mirror of ggml_bridge.cu:29-45 and ggml_abort) ----
static ninfer::ops::gguf::detail::DeviceFacts g_facts[16];
static bool g_facts_ready[16] = {false};

namespace ninfer { namespace ops { namespace gguf { namespace detail {
const DeviceFacts& device_facts() {
    int device = 0;
    cudaGetDevice(&device);
    if (device < 0 || device >= 16) { throw std::invalid_argument("device_facts: device out of range"); }
    if (!g_facts_ready[device]) {
        cudaDeviceProp prop{};
        cudaGetDeviceProperties(&prop, device);
        g_facts[device].cc = prop.major * 100 + prop.minor * 10;
        g_facts[device].sm_count = prop.multiProcessorCount;
        g_facts[device].shared_per_block_optin = prop.sharedMemPerBlockOptin;
        g_facts_ready[device] = true;
    }
    return g_facts[device];
}
}}}}

void ggml_abort(const char* file, int line, const char* fmt, ...) {
    std::fprintf(stderr, "ggml_abort: %s:%d: ", file ? file : "?", line);
    va_list ap; va_start(ap, fmt); std::vfprintf(stderr, fmt, ap); va_end(ap);
    std::fputc('\n', stderr);
    std::abort();
}

using namespace ninfer::ops::gguf::detail;

namespace {

template <int J>
void dispatch(int rows, int k, int cols, char* w, int stride_row_blocks, int* act, float* out, float* fix,
              cudaStream_t s, const MatrixLaunch& cfg) {
    // out is [columns][rows] column-major: the kernel writes dst[j*stride_col_dst + i],
    // so out_column_stride must be the leading dimension (rows), not cols.
    // Engine reference: gguf_linear.cpp:233 `stride = direct ? p.f32_rows : w.n`.
    launch_matrix<GGML_TYPE_IQ3_S, J>(cfg, w, stride_row_blocks, rows, k, act, cols, out, rows, fix, s);
}

bool same_bits(const std::vector<float>& a, const std::vector<float>& b) {
    return a.size() == b.size() && std::memcmp(a.data(), b.data(), a.size() * sizeof(float)) == 0;
}

// Per-J config: the same geometry formulas as select_matrix_launch, but with the config of THAT J.
bool cfg_for_j(int J, int rows, int cols, MatrixLaunch& out, const char*& why) {
    const DeviceFacts& device = device_facts();
    const ggml_cuda_mmq_config config = ggml_cuda_mmq_get_config(GGML_TYPE_IQ3_S, J, false, device.cc);
    if (config.type == GGML_TYPE_COUNT) { why = "unsupported J for this type/arch"; return false; }
    const std::size_t shared = mmq_get_nbytes_shared(config, device.cc);
    if (shared > device.shared_per_block_optin) { why = "shared over device limit"; return false; }

    MatrixLaunch m;
    m.J             = J;
    m.I             = config.I;
    m.threads       = config.nthreads;
    m.shared        = shared;
    m.stream_k      = config.stream_k;
    m.row_tiles     = (rows + m.I - 1) / m.I;
    m.column_tiles  = (cols + m.J - 1) / m.J;
    const int tiles = m.row_tiles * m.column_tiles;
    if (m.stream_k) {
        const int waves      = (tiles + device.sm_count - 1) / device.sm_count;
        const int efficiency = 100 * tiles / (device.sm_count * waves);
        m.blocks             = efficiency >= 90 ? tiles : device.sm_count;
        m.fixup              = (tiles % m.blocks) != 0;
    } else {
        m.blocks = tiles;
        m.fixup  = false;
    }
    if (m.blocks <= 0 || tiles <= 0) { why = "degenerate geometry"; return false; }
    out = m;
    return true;
}

// One block_q8_1_mmq per 128 activation values: 16-byte header + 128 int8.
// Header = 8x half(1.0) == bytes 0x00 0x3C repeated (finite positive as float / half2 / half).
// qs = deterministic int8 pattern so outputs are non-zero and the cross-J check is meaningful.
void fill_activation(unsigned char* p, std::size_t blocks) {
    const std::size_t blk = sizeof(block_q8_1_mmq);
    for (std::size_t b = 0; b < blocks; ++b) {
        unsigned char* q = p + b * blk;
        for (int i = 0; i < 16; i += 2) { q[i] = 0x00; q[i + 1] = 0x3C; }
        for (int i = 0; i < 128; ++i) {
            q[16 + i] = static_cast<unsigned char>(((b * 37 + i * 11 + 5) % 251) - 125);
        }
    }
}
}

int run_bench(int argc, char** argv) {
    const char* out_csv = "mmq_tiles.csv";
    int only_rows = 0, only_cols = 0, only_j = 0;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--csv") == 0 && i + 1 < argc) { out_csv = argv[++i]; }
        else if (std::strcmp(argv[i], "--rows") == 0 && i + 1 < argc) { only_rows = std::atoi(argv[++i]); }
        else if (std::strcmp(argv[i], "--cols") == 0 && i + 1 < argc) { only_cols = std::atoi(argv[++i]); }
        else if (std::strcmp(argv[i], "--j") == 0 && i + 1 < argc) { only_j = std::atoi(argv[++i]); }
        else { out_csv = argv[i]; }
    }

    FILE* f = std::fopen(out_csv, "w");
    if (!f) { std::printf("open csv failed\n"); return 2; }
    std::fprintf(f, "J,I,threads,shared,K_vram,stream_k,row_tiles,column_tiles,tiles,blocks,fixup,heuristic_J,rows,cols,ms,eq128\n");

    const int rows_set[] = {512, 2048, 8192};
    const int cols_set[] = {2048, 8192, 16384};
    const int J_set[] = {16, 32, 64, 128};
    const int k = 4096;
    const int stride_row_blocks = k / 256;   // engine matrix_product_impl: row_bytes / block_bytes

    for (int rows : rows_set) {
        if (only_rows && rows != only_rows) { continue; }
        for (int cols : cols_set) {
            if (only_cols && cols != only_cols) { continue; }
            const std::size_t wbytes = std::size_t(rows) * (k / 256) * 110;
            std::vector<char> host_w(wbytes);
            for (std::size_t i = 0; i < wbytes; ++i) host_w[i] = static_cast<char>((i * 37 + 11) & 0xFF);

            const std::size_t act_blocks = std::size_t(cols) * (k / QK8_1_MMQ);
            const std::size_t act_bytes  = act_blocks * sizeof(block_q8_1_mmq) + kMatrixActivationSlack;
            std::vector<unsigned char> host_act(act_bytes);
            fill_activation(host_act.data(), act_blocks + 128);

            char* dw = nullptr; int* dact = nullptr; float* dout = nullptr;
            cudaMalloc(&dw, wbytes);
            cudaMalloc(&dact, act_bytes);
            cudaMalloc(&dout, std::size_t(rows) * cols * sizeof(float));
            cudaMemcpy(dw, host_w.data(), wbytes, cudaMemcpyHostToDevice);
            cudaMemcpy(dact, host_act.data(), act_bytes, cudaMemcpyHostToDevice);
            cudaMemset(dout, 0, std::size_t(rows) * cols * sizeof(float));

            cudaStream_t stream; cudaStreamCreate(&stream);
            const MatrixLaunch heur = select_matrix_launch<GGML_TYPE_IQ3_S>(rows, cols);
            std::vector<std::vector<float>> outs(4);
            std::vector<double> meds(4, 0.0);
            std::vector<MatrixLaunch> cfgs(4);
            std::vector<int> ok(4, 0);
            float* dfixs[4] = {nullptr, nullptr, nullptr, nullptr};

            for (int ji = 0; ji < 4; ++ji) {
                const int J = J_set[ji];
                if (only_j && J != only_j) { continue; }
                const char* why = "";
                MatrixLaunch cfg;
                if (!cfg_for_j(J, rows, cols, cfg, why)) {
                    std::printf("J=%d rows=%d cols=%d SKIP (%s)\n", J, rows, cols, why);
                    continue;
                }
                cfgs[ji] = cfg;
                ok[ji] = 1;
                std::printf("cfg J=%d I=%d thr=%d shm=%zu sk=%d tiles=%d blk=%d fix=%d\n",
                            J, cfg.I, cfg.threads, cfg.shared, cfg.stream_k ? 1 : 0,
                            cfg.row_tiles * cfg.column_tiles, cfg.blocks, cfg.fixup ? 1 : 0);
                std::fflush(stdout);

                const std::size_t fix_bytes = cfg.fixup
                    ? std::size_t(cfg.blocks) * cfg.J * cfg.I * sizeof(float) : 0;
                float* dfix = nullptr;
                if (fix_bytes) { cudaMalloc(&dfix, fix_bytes); cudaMemset(dfix, 0, fix_bytes); }

                cudaEvent_t a, b; cudaEventCreate(&a); cudaEventCreate(&b);
                for (int w = 0; w < 3; ++w) {
                    if (J == 16) dispatch<16>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                    else if (J == 32) dispatch<32>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                    else if (J == 64) dispatch<64>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                    else dispatch<128>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                }
                std::vector<double> samples;
                for (int it = 0; it < 10; ++it) {
                    cudaEventRecord(a, stream);
                    if (J == 16) dispatch<16>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                    else if (J == 32) dispatch<32>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                    else if (J == 64) dispatch<64>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                    else dispatch<128>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfix, stream, cfg);
                    cudaEventRecord(b, stream); cudaEventSynchronize(b);
                    float ms = 0; cudaEventElapsedTime(&ms, a, b);
                    const cudaError_t st = cudaGetLastError();
                    if (st != cudaSuccess) { std::printf("J=%d rows=%d cols=%d CUDA ERROR: %s\n", J, rows, cols, cudaGetErrorString(st)); }
                    samples.push_back(ms);
                }
                std::sort(samples.begin(), samples.end());
                meds[ji] = samples[samples.size() / 2];
                cudaEventDestroy(a); cudaEventDestroy(b);
                dfixs[ji] = dfix;
            }

            // Clean cross-J comparison: one fresh launch per J with a zeroed dst, AFTER all timing loops
            // (so the timed path is untouched and the ms column stays comparable with v1).
            for (int ji = 0; ji < 4; ++ji) {
                if (!ok[ji]) { continue; }
                const int J = J_set[ji];
                const MatrixLaunch& cfg = cfgs[ji];
                cudaMemset(dout, 0, std::size_t(rows) * cols * sizeof(float));
                if (J == 16) dispatch<16>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfixs[ji], stream, cfg);
                else if (J == 32) dispatch<32>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfixs[ji], stream, cfg);
                else if (J == 64) dispatch<64>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfixs[ji], stream, cfg);
                else dispatch<128>(rows, k, cols, dw, stride_row_blocks, dact, dout, dfixs[ji], stream, cfg);
                cudaStreamSynchronize(stream);
                outs[ji].resize(std::size_t(rows) * cols);
                cudaMemcpy(outs[ji].data(), dout, outs[ji].size() * sizeof(float), cudaMemcpyDeviceToHost);
                if (dfixs[ji]) { cudaFree(dfixs[ji]); dfixs[ji] = nullptr; }
            }

            for (int ji = 0; ji < 4; ++ji) {
                if (!ok[ji]) { continue; }
                const int J = J_set[ji];
                const MatrixLaunch& cfg = cfgs[ji];
                const bool eq = ok[3] ? same_bits(outs[3], outs[ji]) : false;
                const int kv = ggml_cuda_mmq_get_K_vram(GGML_TYPE_IQ3_S, J, false, device_facts().cc);
                std::fprintf(f, "%d,%d,%d,%zu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.3f,%d\n",
                             J, cfg.I, cfg.threads, cfg.shared, kv, cfg.stream_k ? 1 : 0,
                             cfg.row_tiles, cfg.column_tiles,
                             cfg.row_tiles * cfg.column_tiles, cfg.blocks, cfg.fixup ? 1 : 0,
                             heur.J, rows, cols, meds[ji], eq ? 1 : 0);
                std::printf("J=%d rows=%d cols=%d ms=%.3f eq128=%d heurJ=%d I=%d thr=%d shm=%zu kv=%d tiles=%d blk=%d sk=%d fix=%d\n",
                            J, rows, cols, meds[ji], eq ? 1 : 0, heur.J, cfg.I, cfg.threads, cfg.shared, kv,
                            cfg.row_tiles * cfg.column_tiles, cfg.blocks, cfg.stream_k ? 1 : 0, cfg.fixup ? 1 : 0);
            }
            cudaStreamDestroy(stream);
            cudaFree(dw); cudaFree(dact); cudaFree(dout);
        }
    }
    std::fclose(f);
    return 0;
}

int main(int argc, char** argv) {
    try {
        return run_bench(argc, argv);
    } catch (const std::exception& e) {
        std::printf("EXCEPTION: %s\n", e.what());
        std::fflush(stdout);
        return 4;
    }
}
