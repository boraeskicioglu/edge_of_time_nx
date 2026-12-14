// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <atomic>
#include <bit>
#include <cstdint>

namespace eot::nx::deko {
// The 64-byte, word-aligned XMA context is shared with the big-endian guest.
inline void UpdateXmaWord(void* context, unsigned word, uint32_t mask, uint32_t value) {
    if (!mask) return;
    static_assert(std::endian::native == std::endian::little);
    std::atomic_ref<uint32_t> dest(static_cast<uint32_t*>(context)[word]);
    const uint32_t bits = std::byteswap(mask);
    const uint32_t wanted = std::byteswap(value & mask);
    uint32_t old = dest.load(std::memory_order_relaxed);
    while (!dest.compare_exchange_weak(old, (old & ~bits) | wanted,
                                        std::memory_order_release, std::memory_order_relaxed)) {}
}

template<class Context>
void PublishXmaProgress(void* ptr, const Context& before, const Context& after) {
    uint32_t mask = 0;
    if (before.input_buffer_read_offset != after.input_buffer_read_offset) mask |= 0x03ffffffu;
    if (before.error_status != after.error_status) mask |= 0x7c000000u;
    UpdateXmaWord(ptr, 2, mask, after.input_buffer_read_offset | (uint32_t(after.error_status) << 26));
    if (before.current_buffer != after.current_buffer)
        UpdateXmaWord(ptr, 4, 1u << 31, uint32_t(after.current_buffer) << 31);
    if (before.output_buffer_valid && !after.output_buffer_valid)
        UpdateXmaWord(ptr, 1, 1u << 31, 0);
    mask = 0;
    if (before.input_buffer_0_valid && !after.input_buffer_0_valid) mask |= 1u << 20;
    if (before.input_buffer_1_valid && !after.input_buffer_1_valid) mask |= 1u << 21;
    if (before.loop_count != after.loop_count) mask |= 0xffu << 12;
    if (before.output_buffer_write_offset != after.output_buffer_write_offset) mask |= 31u << 27;
    UpdateXmaWord(ptr, 0, mask, (uint32_t(after.loop_count) << 12) | (uint32_t(after.output_buffer_write_offset) << 27));
}
}
