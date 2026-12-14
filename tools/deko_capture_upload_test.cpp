// Compile the dev3 and current UploadFloatFile bodies with a checked ring.
#include "constant_file.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>

using u8 = std::uint8_t;
using u32 = std::uint32_t;
using u64 = std::uint64_t;
struct UploadAlloc { u8* cpu; size_t size; };
struct DeviceView {
    std::array<u8,4096> file{};
    const u8* Bytes(u32 offset, u32 size) const {
        assert(offset == 0 && size <= file.size());
        return file.data();
    }
};
struct VideoState {
    struct { u64 const_file_hits{}, const_file_clean_hits{}, const_file_mask_misses{}, constant_bytes{}; } perf;
};
namespace Settings { bool FastSettersVerify() { return false; } }
#define EOT_WARN(...) ((void)0)
constexpr unsigned kConstantBufferAlignment = 256;
u64 epoch = 0;
u64 UploadRingEpoch() { return epoch; }
std::vector<std::vector<u8>> blocks;
bool UploadAllocate(size_t size, unsigned alignment, UploadAlloc* out) {
    assert(alignment == 256);
    auto& block = blocks.emplace_back(size + 16, 0xa5);
    *out = {block.data(), size};
    return true;
}
namespace rex::memory {
void copy_and_swap_32_unaligned(void* dst, const u32* src, u32 words) {
    auto* in = reinterpret_cast<const u8*>(src);
    auto* out = static_cast<u8*>(dst);
    for (u32 i = 0; i < 4 * words; ++i) out[i] = in[i ^ 3];
}
}
namespace dev3 {
#include "previous-upload.inc"
}
namespace dev4 {
#include "candidate-upload.inc"
}
int main() {
    unsigned count = 0;
    for (unsigned regs = 16; regs <= 256; ++regs) {
        ++epoch;
        blocks.clear();
        DeviceView device;
        for (unsigned i = 0; i < device.file.size(); ++i) device.file[i] = u8(i * 37 + regs);
        VideoState before{}, after{};
        auto compare = [&](u32 stage, u32 requested, u64 dirty) {
            UploadAlloc previous{}, candidate{};
            assert(dev3::UploadFloatFile(before, device, 0, stage, requested, dirty, &previous));
            assert(dev4::UploadFloatFile(after, device, 0, stage, requested, dirty, &candidate));
            std::array<u8,8192> expected{};
            assert(eot::nx::deko::PadFloatFile(expected.data(), expected.size(), previous.cpu, previous.size));
            assert(candidate.size == expected.size());
            assert(std::equal(expected.begin(), expected.end(), candidate.cpu));
            assert(before.perf.const_file_hits == after.perf.const_file_hits);
            ++count;
        };
        for (u32 stage : {0u, 1u}) {
            compare(stage, regs, ~0ull);
            compare(stage, regs, 0);
            compare(stage, regs, ~0ull);
            device.file[0] ^= 127;
            compare(stage, regs, 1);
            compare(stage, 16, 0);
        }
        for (const auto& block : blocks)
            assert(std::all_of(block.end()-16, block.end(), [](u8 v){return v == 0xa5;}));
    }
    std::printf("PASS: %u capture comparisons, both stages, dirty and cached files, allocation guards\n", count);
}
