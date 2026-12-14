#include "xma_fields.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <random>
namespace rex { uint32_t byte_swap(uint32_t value) { return std::byteswap(value); } }
#include "xma_layout.inc" // actual pinned SDK bitfields, LoadWord and Store

int main() {
    std::mt19937 random(6);
    using Words = std::array<uint32_t,16>;
    for (unsigned i=0;i<10000;++i) {
        Words guest{};
        for (auto& word:guest) word=random();
        XMA_CONTEXT_DATA before(guest.data()), after(before);
        if (i&1) after.input_buffer_read_offset=random();
        if (i&2) after.error_status=random();
        if (i&4) after.current_buffer^=1;
        if (i&8) after.output_buffer_valid=0;
        if (i&16) after.input_buffer_0_valid=0;
        if (i&32) after.input_buffer_1_valid=0;
        if (i&64) after.loop_count=random();
        if (i&128) after.output_buffer_write_offset=random();
        // Guest changes since the worker took its input snapshot.
        for(auto& word:guest) word=random();
        XMA_CONTEXT_DATA expected(guest.data());
        if (before.input_buffer_read_offset!=after.input_buffer_read_offset) expected.input_buffer_read_offset=after.input_buffer_read_offset;
        if (before.error_status!=after.error_status) expected.error_status=after.error_status;
        if (before.current_buffer!=after.current_buffer) expected.current_buffer=after.current_buffer;
        if (before.output_buffer_valid && !after.output_buffer_valid) expected.output_buffer_valid=0;
        if (before.input_buffer_0_valid && !after.input_buffer_0_valid) expected.input_buffer_0_valid=0;
        if (before.input_buffer_1_valid && !after.input_buffer_1_valid) expected.input_buffer_1_valid=0;
        if (before.loop_count!=after.loop_count) expected.loop_count=after.loop_count;
        if (before.output_buffer_write_offset!=after.output_buffer_write_offset) expected.output_buffer_write_offset=after.output_buffer_write_offset;
        Words want{};
        expected.Store(want.data());
        eot::nx::deko::PublishXmaProgress(guest.data(),before,after);
        assert(guest==want);
        eot::nx::deko::UpdateXmaWord(guest.data(),9,31u,i);
        expected.output_buffer_read_offset=i;
        expected.Store(want.data());
        assert(guest==want);
    }
    std::puts("PASS: 10000 big-endian XMA context updates, including intervening guest writes");
}
