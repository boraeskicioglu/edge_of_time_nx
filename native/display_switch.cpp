// SPDX-License-Identifier: GPL-3.0-or-later
// Initial native renderer target is Switch Lite / handheld.
#include "platform/display.h"
namespace eot::platform {
Display DisplayFor(void*) { return {1280, 720, 60}; }
uint32_t AutoRenderHeight(const Display&) { return 720; }
const char* AutoResolutionPreset(const Display&) { return "720p"; }
const char* AutoAspectPreset(const Display&) { return "16:9"; }
uint32_t AutoFrameRateLimit(const Display&) { return 30; }
}
