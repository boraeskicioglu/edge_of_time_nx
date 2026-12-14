// SPDX-License-Identifier: GPL-3.0-or-later
#include "guest_gc_compat.h"
#include "core/logging.h"
#include <atomic>
extern "C" void EotGuestGcNullSlot(uint32_t list,uint32_t index,uint32_t remaining,uint32_t kept) {
    static std::atomic<uint32_t> count{0};const uint32_t n=++count;
    if(n<=16 || (n&(n-1))==0)
        EOT_WARN("[guest_gc] null slot #{} list={:#x} index={} remaining={} kept={}; compacting",n,list,index,remaining,kept);
}
