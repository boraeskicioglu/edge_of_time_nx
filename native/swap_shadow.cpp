// SPDX-License-Identifier: GPL-3.0-or-later
#include "swap_shadow.h"
#include "core/logging.h"
#include <mutex>
namespace eot::nx {
bool PrepareNativeSwap(std::uint8_t* base,std::uint32_t device,std::uint32_t front,std::uint32_t lr) {
 static std::mutex mutex;static std::uint64_t primary=0,resubmits=0;
 if(!base || !SwapAddressesValid(device,front))return true;
 std::lock_guard lock(mutex);
 RecordSwapShadow(base+device,base+front);
 const bool resubmit=IsTimeoutResubmit(device,front,lr);
 if(resubmit)++resubmits;else ++primary;
 if((resubmit && resubmits<=4) || (!resubmit && primary%300==0))
  EOT_INFO("[nx_swap] primary={} timeout_filtered={} device={:#x} front={:#x} lr={:#x} shadow_fetch0={:08x}",
    primary,resubmits,device,front,lr,ReadSwapWord(base+device+kSwapShadowOffset+28));
 // The guest's 30-ms event timeout repeats the cached Xbox swap; it contains
 // no new draw/resolve. It must not split or pace the native primary frame.
 return !resubmit;
}
}
