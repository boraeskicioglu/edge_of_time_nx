// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace eot::nx::deko {
// EOT ID 0 is a bitfield. Each guest shader's metadata describes which
// bits it reads. Helpers keep UINT32_MAX and all other IDs retain their value.
constexpr uint32_t ShaderSpecValue(uint32_t id,uint32_t value,uint32_t mask) {
    return id==0 ? value&mask : value;
}
}
