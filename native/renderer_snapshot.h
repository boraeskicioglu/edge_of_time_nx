// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <rex/types.h>
namespace eot::gpu {
struct VideoState;
struct GuestTexture;
bool CaptureTextureFetch(u32 va, u32 (&words)[6]);
GuestTexture *GetGuestTextureWords(VideoState &s, u32 va, const u32 (&words)[6], bool create = true);
void PresentCapturedLocked(VideoState &s, u32 va, const u32 (&words)[6]);
}
