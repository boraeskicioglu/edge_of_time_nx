// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
namespace eot::nx {
// Half-size is an explicit quality choice. Preserve upstream's integer scale
// for auto, full-size and supersampling; use an exact dyadic atlas scale at 512.
inline float ShadowTargetScale(std::int32_t size, float renderScale) {
    if (size == 512) return 0.5f;
    const float want = size > 0 ? float(size) / 1024.0f : renderScale;
    return float(std::clamp<std::int32_t>(std::int32_t(std::lround(want)), 1, 8));
}
}
