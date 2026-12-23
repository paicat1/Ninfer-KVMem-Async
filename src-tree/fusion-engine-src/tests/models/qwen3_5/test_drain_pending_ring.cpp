// Unit test for the pending-demote ring drain loop (detail::drain_pending_ring_loop).
// ProgramImpl cannot be constructed in a unit test (execution::Parameters + SequencePlanImpl +
// DeviceContext + StartupObserver), so the loop body factored out in program_impl.h is exercised
// here with a fake ring of the same shape (live / claimed_pages / retire_slot() / pop()).
#include "models/qwen3_5/program/program_impl.h"

#include <cstdint>
#include <iostream>
#include <string_view>
#include <vector>

namespace {

int failures = 0;

void expect(bool condition, std::string_view message) {
    if (condition) { return; }
    ++failures;
    std::cerr << "FAIL: " << message << '\n';
}

struct FakeSlot {
    std::uint32_t claimed_pages = 0;
    std::uint32_t id            = 0;
};

struct FakeRing {
    std::vector<FakeSlot> slots;
    std::uint32_t tail          = 0;
    std::uint32_t live          = 0;
    std::uint32_t claimed_pages = 0;
    FakeSlot* retire_slot() { return live == 0 ? nullptr : &slots[tail]; }
    void pop() {
        if (live == 0) { return; }
        tail = (tail + 1U) % static_cast<std::uint32_t>(slots.size());
        --live;
    }
};

void test_empty_ring_is_noop() {
    FakeRing ring;
    ring.slots.resize(2);
    ring.live          = 0;
    ring.claimed_pages = 0;
    std::uint32_t calls = 0;
    ninfer::models::qwen3_5::detail::drain_pending_ring_loop(&ring, [&](FakeSlot&) { ++calls; });
    expect(calls == 0, "empty ring: drain callback is not invoked");
    expect(ring.live == 0, "empty ring: live stays 0");
    expect(ring.claimed_pages == 0, "empty ring: claimed_pages stays 0");
}

void test_null_ring_is_noop() {
    std::uint32_t calls = 0;
    ninfer::models::qwen3_5::detail::drain_pending_ring_loop(
        static_cast<FakeRing*>(nullptr), [&](FakeSlot&) { ++calls; });
    expect(calls == 0, "null ring: drain callback is not invoked");
}

void test_live_ring_drains_to_zero() {
    FakeRing ring;
    ring.slots.resize(3);
    ring.slots[0].id = 0; ring.slots[0].claimed_pages = 10;
    ring.slots[1].id = 1; ring.slots[1].claimed_pages = 20;
    ring.slots[2].id = 2; ring.slots[2].claimed_pages = 30;
    ring.live          = 3;
    ring.claimed_pages = 60;
    std::vector<std::uint32_t> visited;
    ninfer::models::qwen3_5::detail::drain_pending_ring_loop(&ring, [&](FakeSlot& slot) {
        visited.push_back(slot.id);
    });
    expect(visited.size() == 3, "live=3 ring: retire callback runs 3 times");
    expect(visited == std::vector<std::uint32_t>({0, 1, 2}), "live=3 ring: FIFO slot order 0,1,2");
    expect(ring.live == 0, "live=3 ring: live reaches 0");
    expect(ring.claimed_pages == 0, "live=3 ring: claimed_pages reaches 0");
    expect(ring.tail == 0, "live=3 ring: tail wraps back to 0");
}

}  // namespace

int main() {
    test_empty_ring_is_noop();
    test_null_ring_is_noop();
    test_live_ring_drains_to_zero();
    if (failures == 0) { std::cout << "ok\n"; }
    return failures == 0 ? 0 : 1;
}
