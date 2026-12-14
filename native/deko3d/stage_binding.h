// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace eot::nx::deko {
template<class T> constexpr uint32_t ChangedShaderStages(bool known,const T* const before[3],const T* const after[3]) {
    uint32_t mask=0;
    for(unsigned i=0;i<3;++i)if(!known || before[i]!=after[i])mask|=1u<<i;
    return mask;
}
}
