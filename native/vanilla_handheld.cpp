// SPDX-License-Identifier: GPL-3.0-or-later
// Retain the disc's original 16:9 camera/movie behavior in the first native build.
// The upstream widescreen and free-camera patches use title-update addresses.
#include "gpu/patches/aspect_ratio.h"
#include "goliath/debug/freecam.h"
namespace eot::gpu {
float ConfiguredAspectRatio() { return 16.0f / 9.0f; }
void ApplyAspectRatio() {}
bool TakeMovieDrawnFlag() { return false; }
bool TakeMovieResolveSkip() { return false; }
}
namespace eot::debug {
bool FreecamDrawTwoSided() { return false; }
}
