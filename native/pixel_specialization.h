// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <plume_render_interface.h>
#include <cstdint>
#include <vector>
namespace eot::nx {
// UINT32_MAX selects the original shared-constant path. Zero is used only
// for the four host formats whose guest render targets never set either bit.
std::uint32_t PixelOutputConstant(plume::RenderFormat format, std::uint32_t targets, bool enabled,
                                  std::uint32_t layout_flags=0);
bool SpecializePixelOutput(std::vector<std::uint8_t>& spirv);
bool PrepareGuestShader(std::vector<std::uint8_t>& spirv, bool pixel, bool enabled);
struct PixelSpecializationCounters { std::uint64_t modules, sites, float_pipelines; };
PixelSpecializationCounters PixelSpecializationStatistics();
}
