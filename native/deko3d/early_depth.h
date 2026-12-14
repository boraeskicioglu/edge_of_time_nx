// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
namespace eot::nx::deko {
// An early depth/stencil test cannot commit writes a later discard must undo.
// The shader builder also excludes depth exports and shader memory side effects.
constexpr bool EarlyDepthSafe(bool depthWrite,bool stencilEnabled,uint32_t writeMask,bool frontKeep,bool backKeep) {
    return !depthWrite && (!stencilEnabled || !(writeMask&0xffu) || (frontKeep && backKeep));
}
bool EarlyDepthEnabled();
}
