// SPDX-License-Identifier: GPL-3.0-or-later
#include "game_support.h"
#include "core/logging.h"
#include <rex/cvar.h>
#include <switch.h>

REXCVAR_DEFINE_BOOL(eot_deko_handheld_460, true, "EdgeOfTime/Deko3d",
                    "Request the handheld 1020/460.8/1331.2 MHz APM profile at startup")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);

namespace eot::nx::deko {
namespace {
constexpr u32 kHandheld460 = 0x92220008;
struct ClockRequest {
    bool acquired = false;
    u32 previous = 0;
    ~ClockRequest() {
        if (!acquired) return;
        u32 current = 0;
        if (R_SUCCEEDED(apmGetPerformanceConfiguration(ApmPerformanceMode_Normal, &current)) &&
            current == kHandheld460)
            apmSetPerformanceConfiguration(ApmPerformanceMode_Normal, previous);
        apmExit();
    }
};
}
void RequestHandheldClock() {
    static ClockRequest request;
    if (request.acquired || !REXCVAR_GET(eot_deko_handheld_460)) return;
    Result rc = apmInitialize();
    if (R_FAILED(rc)) {
        EOT_WARN("[deko_clock] APM initialization failed rc={:#x}", rc);
        return;
    }
    ApmPerformanceMode mode = ApmPerformanceMode_Invalid;
    rc = apmGetPerformanceMode(&mode);
    if (R_SUCCEEDED(rc) && mode == ApmPerformanceMode_Normal) {
        rc = apmGetPerformanceConfiguration(mode, &request.previous);
        if (R_SUCCEEDED(rc) && request.previous != kHandheld460) {
            rc = apmSetPerformanceConfiguration(mode, kHandheld460);
            request.acquired = R_SUCCEEDED(rc);
        }
        EOT_INFO("[deko_clock] handheld requested={:#x} previous={:#x} rc={:#x}; actual clocks in rex_profile.log",
                 kHandheld460, request.previous, rc);
    } else {
        EOT_INFO("[deko_clock] mode={} rc={:#x}; skipping handheld request", int(mode), rc);
    }
    if (!request.acquired) apmExit();
}
}
