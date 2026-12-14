// SPDX-License-Identifier: GPL-3.0-or-later
// Switch disc 0.0.0.2 live post-effect and shadow-parameter hooks.
// Verified against out/disc-audit/generated/default:
//   sub_8212E870 -> RenderComposition_ExecuteChain (r4+288 flags, r4+21 bloom byte)
//   sub_820B6450 -> GLAPICamera_ShadowMapSetParams (r5 -> 72B ShadowMapParams: +12 cascades, +16 distance, +56 auto-split)
#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdint>

#include <rex/hook.h>
#include "core/logging.h"
#include "core/memory_helpers.h"
#include "gpu/settings.h"

REX_EXTERN(__imp__sub_8212E870);
REX_EXTERN(__imp__sub_820B6450);

namespace {
using eot::gpu::Settings;

constexpr uint32_t kPostFxDepthOfField = 1u << 1;
constexpr uint32_t kPostFxMotionBlur = 1u << 2;
constexpr uint32_t kPostFxColorization = 1u << 8;
constexpr uint32_t kPostFxCameraMotionBlur = 1u << 14;
constexpr uint32_t kPostFxBokeh = 1u << 15;

constexpr uint32_t kCommandFlags = 288;
constexpr uint32_t kCommandBloomEnable = 21;

constexpr uint32_t kShadowCascades = 12;
constexpr uint32_t kShadowDistance = 16;
constexpr uint32_t kShadowAutoSplit = 56;

uint32_t DisabledPostStages() {
  uint32_t mask = 0;
  if (!Settings::DepthOfField())
    mask |= kPostFxDepthOfField | kPostFxBokeh;
  if (!Settings::MotionBlur())
    mask |= kPostFxMotionBlur | kPostFxCameraMotionBlur;
  if (!Settings::ColorGrading())
    mask |= kPostFxColorization;
  return mask;
}
}  // namespace

REX_HOOK_RAW(sub_8212E870) {
  const uint32_t cmd = ctx.r4.u32;
  if (cmd) {
    const uint32_t flags = eot::mem::load<uint32_t>(cmd + kCommandFlags);
    const uint8_t bloom = eot::mem::load<uint8_t>(cmd + kCommandBloomEnable);
    const uint32_t mask = DisabledPostStages();
    const bool bloom_off = !Settings::Bloom() && bloom != 0;
    if (mask & flags)
      eot::mem::store<uint32_t>(cmd + kCommandFlags, flags & ~mask);
    if (bloom_off)
      eot::mem::store<uint8_t>(cmd + kCommandBloomEnable, 0);
  }
  __imp__sub_8212E870(ctx, base);
}

REX_HOOK_RAW(sub_820B6450) {
  const uint32_t params = ctx.r5.u32;
  if (params) {
    const int32_t cascades = Settings::ShadowCascades();
    const uint32_t had = eot::mem::load<uint32_t>(params + kShadowCascades);
    if (cascades >= 1 && cascades <= 4 && static_cast<uint32_t>(cascades) != had) {
      eot::mem::store<uint32_t>(params + kShadowCascades, static_cast<uint32_t>(cascades));
      bool auto_split = false;
      for (uint32_t i = had; i < static_cast<uint32_t>(cascades); ++i) {
        const float start = std::bit_cast<float>(eot::mem::load<uint32_t>(params + 24 + 8 * i));
        const float end = std::bit_cast<float>(eot::mem::load<uint32_t>(params + 28 + 8 * i));
        if (!(end > start))
          auto_split = true;
      }
      if (auto_split)
        eot::mem::store<uint32_t>(params + kShadowAutoSplit, 1u);
    }
    const double scale = std::clamp(Settings::ShadowDistanceScale(), 0.25, 4.0);
    if (scale != 1.0) {
      const float dist = std::bit_cast<float>(eot::mem::load<uint32_t>(params + kShadowDistance));
      if (dist > 0.0f) {
        const float scaled = static_cast<float>(static_cast<double>(dist) * scale);
        eot::mem::store<uint32_t>(params + kShadowDistance, std::bit_cast<uint32_t>(scaled));
      }
    }
  }
  __imp__sub_820B6450(ctx, base);
}
