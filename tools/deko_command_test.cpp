#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>

constexpr unsigned DkBarrier_None = 0, DkBarrier_Fragments = 2, DkBarrier_Full = 4;
constexpr unsigned DkInvalidateFlags_Descriptors = 1, DkInvalidateFlags_Shader = 2, ImageCache = 4;
using Command = std::pair<unsigned, unsigned>;
std::vector<Command> barriers, restarts;
void dkCmdBufBarrier(int, unsigned mode, unsigned flags) { barriers.emplace_back(mode,flags); }
void dkCmdBufSetPrimitiveRestart(int, bool enabled, unsigned index) { restarts.emplace_back(enabled,index); }

struct Device {
    std::atomic<uint64_t> descriptorEpoch{1}, codeEpoch{1};
};
struct Deko3DCommandList {
    int cmd = 0;
    Device* device;
    uint64_t descriptorEpoch = 1, shaderEpoch = 1;
    bool pendingBarrier = false, restartKnown = false, restartEnabled = false;
    uint32_t pendingBarrierInvalidate = 0, pendingBarrierMode = 0, restartIndex = 0;
    void setPrimitiveRestart(bool enable, uint32_t index);
    void flushDescriptorInvalidate();
    void flushBarriers() {
        dkCmdBufBarrier(cmd,pendingBarrierMode,pendingBarrierInvalidate);
        pendingBarrier = false;
        pendingBarrierInvalidate = 0;
    }
};
#include "command_adapters.inc"

int main() {
    Device device;
    Deko3DCommandList list{.device=&device};
    list.flushDescriptorInvalidate();
    assert(barriers.empty());
    ++device.descriptorEpoch;
    list.flushDescriptorInvalidate();
    ++device.codeEpoch;
    list.pendingBarrier = true;
    list.pendingBarrierMode = DkBarrier_Fragments;
    list.pendingBarrierInvalidate = ImageCache;
    list.flushDescriptorInvalidate();
    ++device.descriptorEpoch;
    ++device.codeEpoch;
    list.pendingBarrier = true;
    list.pendingBarrierMode = DkBarrier_Full;
    list.flushDescriptorInvalidate();
    list.flushDescriptorInvalidate();
    const std::vector<Command> expectedBarriers{{0,1},{2,6},{4,3}};
    assert(barriers==expectedBarriers);
    list.setPrimitiveRestart(false,0);
    list.setPrimitiveRestart(false,UINT32_MAX);
    list.setPrimitiveRestart(true,65535);
    list.setPrimitiveRestart(true,65535);
    list.setPrimitiveRestart(true,UINT32_MAX);
    list.setPrimitiveRestart(false,0);
    list.restartKnown = false;
    list.setPrimitiveRestart(false,0);
    const std::vector<Command> expectedRestarts{{0,0},{1,65535},{1,UINT32_MAX},{0,0},{0,0}};
    assert(restarts==expectedRestarts);
    std::puts("PASS: descriptor/shader invalidation, merged ordering, strip/list index restart and list reset");
}
