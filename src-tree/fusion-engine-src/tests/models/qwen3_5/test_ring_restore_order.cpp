#include "core/device.h"
#include "models/qwen3_5/program/storage/host_kv_store.h"
#include "models/qwen3_5/program/storage/kv_store.h"
#include "models/qwen3_5/program/storage/state_store.h"

#include "models/qwen3_5/state/state_image.h"

#include <cuda_runtime.h>

#include <cstdint>
#include <exception>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace {

namespace store = ninfer::models::qwen3_5::detail;

int failures = 0;

void expect(bool condition, std::string_view message) {
    if (condition) { return; }
    ++failures;
    std::cerr << "FAIL: " << message << '\n';
}

bool cuda_unavailable(cudaError_t error) {
    return error == cudaErrorNoDevice || error == cudaErrorInsufficientDriver;
}

bool contains_page(const std::vector<std::uint32_t>& pages, std::uint32_t page) {
    for (const std::uint32_t candidate : pages) {
        if (candidate == page) { return true; }
    }
    return false;
}

}  // namespace

// Part 1: production helper add_seam_neighbors (context.cpp:1882, external linkage in detail).
namespace ninfer::models::qwen3_5::detail {
std::vector<std::uint32_t> add_seam_neighbors(std::vector<std::uint32_t> ranked,
                                              std::uint32_t begin, std::uint32_t end,
                                              std::uint32_t budget, std::uint32_t reach);
}

namespace {

void test_seam_neighbor_forward_page() {
    // Short ranked input: the helper breaks once out.size() >= budget (context.cpp:1900/1905/1907),
    // so 1306 must be reached before the budget is exhausted.
    const std::vector<std::uint32_t> forward =
        store::add_seam_neighbors({1306}, 225, 1371, 540, 1);
    expect(forward.size() <= 540, "forward neighbour result stays within budget");
    expect(contains_page(forward, 1307), "end=1371 adds forward neighbour 1307 for ranked={1306}");
    expect(forward == std::vector<std::uint32_t>({1306, 1307, 1305}),
           "ranked={1306} expands to {1306, 1307, 1305}");

    const std::vector<std::uint32_t> clamped =
        store::add_seam_neighbors({1306}, 225, 1307, 540, 1);
    expect(!contains_page(clamped, 1307), "end=1307 excludes forward neighbour 1307");
    expect(clamped == std::vector<std::uint32_t>({1306, 1305}),
           "ranked={1306} with end=1307 expands to {1306, 1305}");

    const std::vector<std::uint32_t> multi =
        store::add_seam_neighbors({225, 1306}, 225, 1371, 540, 1);
    expect(contains_page(multi, 1307), "multi ranked={225, 1306} still adds 1307");
    expect(multi == std::vector<std::uint32_t>({225, 226, 1306, 1307, 1305}),
           "ranked={225, 1306} expands without crossing below begin 225");
}

void test_logical_page_out_of_range(ninfer::DeviceContext& device) {
    ninfer::LayoutBuilder builder;
    ninfer::DeviceKVPagePoolSpec page_spec{
        .page_group_count = 8,
        .geometry =
            {
                .page_tokens        = static_cast<std::uint32_t>(ninfer::kPagedKVPageSize),
                .device_plane_order = ninfer::PagedKVPlaneOrder::PageMajor,
                .planes = {{.dtype = ninfer::DType::BF16, .leading_extent = 8, .head_extent = 2}},
            },
    };
    const ninfer::DeviceKVPagePoolLayout page_layout =
        ninfer::plan_device_kv_page_pool(builder, page_spec);
    const ninfer::KVExecutionTableLayout table_layout =
        ninfer::plan_kv_execution_tables(builder, {.logical_page_capacity = 4, .table_rows = 2});
    ninfer::DeviceArena arena(builder.finish(256));
    const ninfer::DeviceSpan backing{arena.base(), arena.capacity()};
    ninfer::DeviceKVPagePool physical_pages(backing, page_layout);
    ninfer::KVExecutionTablePool physical_tables(backing, table_layout, physical_pages);
    store::LogicalKVPageStore pages(physical_pages, physical_pages.capacity_pages() + 8U);
    store::KVAddressSpaceStore addresses(pages, physical_tables, 4, 4);

    const auto address = addresses.create_active(3, 0, {});
    expect(address.has_value(), "active KV address allocation");
    if (!address.has_value()) { return; }
    addresses.ensure_mapped_to_tokens(*address, 65, device.stream);
    device.synchronize();
    const std::uint32_t mapped = addresses.mapped_pages(*address);
    expect(mapped == 2, "fixture maps 2 pages (65 tokens)");

    bool threw = false;
    std::string_view message;
    try {
        (void)addresses.logical_page(*address, mapped);
    } catch (const std::out_of_range& error) {
        threw = true;
        message = error.what();
    }
    expect(threw, "logical_page(page == mapped_pages) throws std::out_of_range");
    expect(message.find("KV logical page is outside the address space") != std::string_view::npos,
           "out_of_range carries the KV logical page message");
}

}  // namespace

int main() {
    test_seam_neighbor_forward_page();

    int count                   = 0;
    const cudaError_t count_err = cudaGetDeviceCount(&count);
    if (cuda_unavailable(count_err) || count == 0) {
        std::cout << "SKIP: no usable CUDA device (part2)\n";
        if (failures == 0) { std::cout << "part1 ok\n"; }
        return 77;
    }
    CUDA_CHECK(count_err);

    try {
        ninfer::DeviceContext device(0);
        test_logical_page_out_of_range(device);
        device.synchronize();
    } catch (const std::exception& error) {
        std::cerr << "FAIL: unexpected exception: " << error.what() << '\n';
        return 1;
    }
    if (failures == 0) { std::cout << "ok\n"; }
    return failures == 0 ? 0 : 1;
}
