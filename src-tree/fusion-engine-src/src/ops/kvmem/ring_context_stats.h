// ring_context_stats.h — 请求级 ring 上下文统计单例（2026-12-14：请求级 ring 上下文统计，text+mapped 为唯一事实源）
// 约束：KVMem ring 路径要求 max_concurrency=1（引擎已拒绝 C>1），故进程级单例对当前请求正确。
// 读侧：serve 层在响应组装时读快照；写侧：context.cpp 在 mask 安装 / retrieve 恢复处更新。
// 中文注释说明用途，代码 ASCII。
#pragma once
#include <atomic>
#include <cstdint>

namespace ninfer {
namespace ring_stats {

struct Snapshot {
    std::uint32_t span_pages      = 0;
    std::uint32_t resident_pages  = 0;
    std::uint32_t hidden_max      = 0;
    std::uint32_t hidden_final    = 0;
    std::uint32_t mid_max         = 0;
    std::uint32_t mid_final       = 0;
    std::uint32_t budget_pages    = 0;
    std::uint32_t restored_pages  = 0;
    std::uint32_t backend_hidden_max = 0;
    std::uint32_t planned_pages       = 0;
    std::uint32_t deficit_max_pages   = 0;
    std::uint32_t pool_pages          = 0;
    std::uint32_t identity_diff_max   = 0;
};

struct State {
    std::atomic<std::uint32_t> span{0};
    std::atomic<std::uint32_t> resident{0};
    std::atomic<std::uint32_t> hidden_max{0};
    std::atomic<std::uint32_t> hidden_final{0};
    std::atomic<std::uint32_t> mid_max{0};
    std::atomic<std::uint32_t> mid_final{0};
    std::atomic<std::uint32_t> budget{0};
    std::atomic<std::uint32_t> restored{0};
    std::atomic<std::uint32_t> backend_hidden_max{0};
    std::atomic<std::uint32_t> planned{0};
    std::atomic<std::uint32_t> deficit_max{0};
    std::atomic<std::uint32_t> pool{0};
    std::atomic<std::uint32_t> diag_seq{0};
    std::atomic<std::uint32_t> identity_diff_max{0};

    void reset() noexcept {
        span.store(0, std::memory_order_relaxed);
        resident.store(0, std::memory_order_relaxed);
        hidden_max.store(0, std::memory_order_relaxed);
        hidden_final.store(0, std::memory_order_relaxed);
        mid_max.store(0, std::memory_order_relaxed);
        mid_final.store(0, std::memory_order_relaxed);
        budget.store(0, std::memory_order_relaxed);
        restored.store(0, std::memory_order_relaxed);
        backend_hidden_max.store(0, std::memory_order_relaxed);
        planned.store(0, std::memory_order_relaxed);
        deficit_max.store(0, std::memory_order_relaxed);
        pool.store(0, std::memory_order_relaxed);
        diag_seq.store(0, std::memory_order_relaxed);
        identity_diff_max.store(0, std::memory_order_relaxed);
    }

    std::uint32_t bump_diag_seq() noexcept {
        return diag_seq.fetch_add(1, std::memory_order_relaxed) + 1U;
    }

    // text + site=mapped only（schema 唯一事实源）；backend 只记 diag max。
    // planned=选中集页数，restored=选中集在本轮结束时的驻留数（含本就驻留页）；
    //   planned-restored 因此是"选中集驻留缺口"，不是 H2D 失败计数。
    void on_mask(const char* which, const char* site, std::uint32_t span_p, std::uint32_t resident_p,
                 std::uint32_t hidden_p, std::uint32_t mid_hidden_p,
                 std::uint32_t pool_usable_p = 0) noexcept {
        if (which == nullptr || site == nullptr) { return; }
        const bool is_text = (which[0] == 't');
        const bool is_mapped = (site[0] == 'm');
        if (is_text && is_mapped) { pool.store(pool_usable_p, std::memory_order_relaxed); }
        if (!(is_text && is_mapped)) {
            if (!is_text) {
                const std::uint32_t prev = backend_hidden_max.load(std::memory_order_relaxed);
                if (hidden_p > prev) { backend_hidden_max.store(hidden_p, std::memory_order_relaxed); }
            }
            return;
        }
        span.store(span_p, std::memory_order_relaxed);
        resident.store(resident_p, std::memory_order_relaxed);
        hidden_final.store(hidden_p, std::memory_order_relaxed);
        mid_final.store(mid_hidden_p, std::memory_order_relaxed);
        if (hidden_p > hidden_max.load(std::memory_order_relaxed)) {
            hidden_max.store(hidden_p, std::memory_order_relaxed);
        }
        if (mid_hidden_p > mid_max.load(std::memory_order_relaxed)) {
            mid_max.store(mid_hidden_p, std::memory_order_relaxed);
        }
        const std::uint32_t structural_now = span_p > pool_usable_p ? span_p - pool_usable_p : 0U;
        const std::uint32_t cap_now        = span_p < pool_usable_p ? span_p : pool_usable_p;
        const std::uint32_t unfilled_now   = cap_now > resident_p ? cap_now - resident_p : 0U;
        const std::uint32_t expected_now   = structural_now + unfilled_now;
        const std::uint32_t d_id = hidden_p > expected_now ? hidden_p - expected_now : expected_now - hidden_p;
        if (d_id > identity_diff_max.load(std::memory_order_relaxed)) {
            identity_diff_max.store(d_id, std::memory_order_relaxed);
        }
    }

    void on_retrieve_budget(std::uint32_t budget_p) noexcept {
        budget.store(budget_p, std::memory_order_relaxed);
    }
    void on_retrieve_restored(std::uint32_t restored_p) noexcept {
        restored.store(restored_p, std::memory_order_relaxed);
        // 亏空取历史最大（max 语义），不回退覆盖。
        const std::uint32_t p = planned.load(std::memory_order_relaxed);
        const std::uint32_t d = p > restored_p ? p - restored_p : 0U;
        if (d > deficit_max.load(std::memory_order_relaxed)) {
            deficit_max.store(d, std::memory_order_relaxed);
        }
    }
    void on_retrieve_planned(std::uint32_t planned_p) noexcept {
        planned.store(planned_p, std::memory_order_relaxed);
    }

    Snapshot snapshot() const noexcept {
        Snapshot s;
        s.span_pages         = span.load(std::memory_order_relaxed);
        s.resident_pages     = resident.load(std::memory_order_relaxed);
        s.hidden_max         = hidden_max.load(std::memory_order_relaxed);
        s.hidden_final       = hidden_final.load(std::memory_order_relaxed);
        s.mid_max            = mid_max.load(std::memory_order_relaxed);
        s.mid_final          = mid_final.load(std::memory_order_relaxed);
        s.budget_pages       = budget.load(std::memory_order_relaxed);
        s.restored_pages     = restored.load(std::memory_order_relaxed);
        s.backend_hidden_max = backend_hidden_max.load(std::memory_order_relaxed);
        s.planned_pages      = planned.load(std::memory_order_relaxed);
        // 读点在 snapshot：保留历史 max，并以当前 planned/restored 对
        // 再取一次 max（无行为变化；语义见 V3：planned-restored=选中集驻留缺口，restored 含本就驻留页）。
        const std::uint32_t cur_deficit =
            s.planned_pages > s.restored_pages ? s.planned_pages - s.restored_pages : 0U;
        const std::uint32_t hist = deficit_max.load(std::memory_order_relaxed);
        s.deficit_max_pages = cur_deficit > hist ? cur_deficit : hist;
        s.pool_pages         = pool.load(std::memory_order_relaxed);
        s.identity_diff_max  = identity_diff_max.load(std::memory_order_relaxed);
        return s;
    }
};

inline State& state() noexcept {
    static State s;
    return s;
}

} // namespace ring_stats
} // namespace ninfer
