// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstddef>
#include <cstring>
namespace eot::nx::deko {
inline constexpr size_t FloatFileCapacity=8192;
inline bool PadFloatFile(void* destination,size_t capacity,const void* input,size_t bytes){
    if(!destination||!input||capacity!=FloatFileCapacity||!bytes||bytes>FloatFileCapacity)return false;
    std::memset(destination,0,capacity);
    std::memcpy(destination,input,bytes);
    return true;
}
}
