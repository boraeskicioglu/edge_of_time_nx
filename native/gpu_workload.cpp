// SPDX-License-Identifier: GPL-3.0-or-later
#include "gpu_workload.h"
#include "core/logging.h"
#include <atomic>
namespace { std::atomic<bool> profileSceneReady{false}; }
#ifdef EOT_DEKO3D
namespace { std::atomic<bool> slowGameWindow{false}; }
namespace eot::gpu {
void ObserveCombatWindow(double wallMs, double gpuMs, bool complete) {
    // Single render-thread writer. A loading stall or GPU-bound menu should
    // not consume the only 30-second guest stack capture.
    static unsigned consecutive = 0;
    if (complete && wallMs >= 75.0 && gpuMs > 0 && wallMs - gpuMs >= 20.0) {
        if (consecutive < 2 && ++consecutive == 2)
            slowGameWindow.store(true, std::memory_order_release);
    } else {
        consecutive = 0;
    }
}
}
#endif
extern "C" bool EotSwitchPerfSceneReady() {
#ifdef EOT_DEKO3D
    if (!slowGameWindow.load(std::memory_order_acquire)) return false;
#endif
    return profileSceneReady.load(std::memory_order_acquire);
}
namespace eot::nx {
namespace { MainDrawCensus census; }
void NoteMainSceneDraw(std::uint64_t vs,std::uint64_t ps,std::uint32_t elements,
                       bool additive,bool vertexUniform,bool pixelUniform) {
    census.Add(vs,ps,elements,additive,vertexUniform,pixelUniform);
    static bool armed=false;
    if(!armed && census.total>=4096) {
        armed=true;
        profileSceneReady.store(true,std::memory_order_release);
    }
}
void ReportMainSceneDraws() {
    EOT_INFO("[nx_main_draws] 300 presents: full 16f+depth draws={} overflow={}; draw counts, not per-shader GPU times",
             census.total,census.overflow);
    census.Top(8,[](const MainDrawRow& row) {
        EOT_INFO("[nx_main_shader] vs={:016x} ps={:016x} add={} draws={} elements={} vertex_ubo={} pixel_ubo={}",
                 row.vs,row.ps,row.additive,row.draws,row.elements,row.vertexUniform,row.pixelUniform);
    });
    census.Reset();
}
}
