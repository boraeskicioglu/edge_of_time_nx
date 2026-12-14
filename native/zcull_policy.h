// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>

namespace eot::nx {
// Private extension of Plume's flags. Included by both checked source adapters.
// Never set on uploaded textures, resolve mirrors, shadow atlases or MSAA twins.
constexpr uint32_t kDepthAttachmentOnly = 1u << 31;
bool ZcullEnabled();
constexpr bool SceneDepthEligible(bool enabled, bool depth, uint32_t width,
                                  uint32_t height, uint32_t samples, uint32_t msaa) {
  return enabled && depth && width == 1120 && height == 632 && samples == 1 && msaa <= 1;
}
constexpr uint32_t TextureUsage(uint32_t usage, uint32_t flags, uint32_t transferDst) {
  return (flags & kDepthAttachmentOnly) ? usage & ~transferDst : usage;
}
constexpr uint32_t ClearPassMask(uint32_t flags, bool readOnly, bool depth, bool stencil,
                                uint32_t rectCount, uint32_t width, uint32_t height,
                                uint32_t depthWidth, uint32_t depthHeight) {
  return (flags & kDepthAttachmentOnly) && !readOnly && rectCount == 0 &&
         width == depthWidth && height == depthHeight
             ? uint32_t(depth) | (uint32_t(stencil) << 1) : 0;
}
}
