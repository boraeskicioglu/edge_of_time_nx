// Exercise the actual allocator with both Vulkan descriptor capacities.
#include <vector>
#include <cstdint>
#include <cassert>
#include <cstdio>
using u32=uint32_t;
static u32 high=0,notes=0;
namespace eot::nx{void NoteTextureDescriptor(u32 slot){if(slot+1>high)high=slot+1;++notes;}}
namespace eot::gpu{
#include "descriptor-constants.inc"
struct VideoState{std::vector<bool> descriptor_slot_used;};
#include "actual-descriptor-allocator.inc"
}
int main(){using namespace eot::gpu;unsigned cases=0;
 for(u32 capacity:{16384u,32768u}){
  VideoState s;s.descriptor_slot_used.assign(capacity,true);auto before=notes;
  assert(AllocateDescriptorSlot(s)==kInvalidDescriptorIndex&&notes==before);++cases;
  for(u32 hole:{kNullTextureDescriptorCount,kNullTextureDescriptorCount+1,capacity/2,capacity-2,capacity-1}){
   s.descriptor_slot_used[hole]=false;before=notes;assert(AllocateDescriptorSlot(s)==hole&&s.descriptor_slot_used[hole]&&notes==before+1);++cases;
   before=notes;assert(AllocateDescriptorSlot(s)==kInvalidDescriptorIndex&&notes==before);++cases;
  }
  assert(high==capacity);
 }
 VideoState s;assert(AllocateDescriptorSlot(s)==kInvalidDescriptorIndex);++cases;
 s.descriptor_slot_used.assign(kNullTextureDescriptorCount,true);assert(AllocateDescriptorSlot(s)==kInvalidDescriptorIndex);++cases;
 std::printf("PASS: %u actual texture allocator cases; both capacities, reserved slots, last slot, exhaustion and high-water tracking\n",cases);
}
