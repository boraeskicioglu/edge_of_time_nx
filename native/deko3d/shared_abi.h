// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <cstdint>
namespace eot::nx::deko {
// EOT SharedConstants, not Renut's different shared block. Do not write these
// packed words back into guest memory or the Vulkan renderer's snapshot.
using SharedWords = std::array<std::uint32_t,236>;
inline constexpr unsigned kTextureWords=64,kSamplerWord=64,kSamplerWords=16;
inline bool PackSharedWords(const SharedWords& source,SharedWords& output){
    for(unsigned i=0;i<kTextureWords;++i)if(source[i]>0xfffffu)return false;
    for(unsigned i=0;i<kSamplerWords;++i)if(source[kSamplerWord+i]>0xfffu)return false;
    output=source;
    for(unsigned i=0;i<kSamplerWords;++i)output[kSamplerWord+i]=source[kSamplerWord+i]<<20;
    return true;
}
}
