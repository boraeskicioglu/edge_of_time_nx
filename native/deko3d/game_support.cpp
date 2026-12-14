// SPDX-License-Identifier: GPL-3.0-or-later
#include "game_support.h"
#include "lazy_glsl.h"
#include "pso_record_writer.h"
#include "early_depth.h"
#ifdef EOT_DEKO_ULTIMATE
#include "zstd_dksh_cache.h"
#endif
#include "core/logging.h"
#include <plume_deko3d.h>
#include <rex/cvar.h>
#include <atomic>
#include <condition_variable>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <thread>
#include <vector>
REXCVAR_DEFINE_BOOL(eot_deko_conservative,false,"EdgeOfTime/Deko3d","Disable depth compression, Zcull and barrier merging for bring-up diagnostics")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_stage_binds,true,"EdgeOfTime/Deko3d","Bind only changed shader stages after the command list's first full bind")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_query_table,true,"EdgeOfTime/Deko3d","Use descriptor view dimensions in two precompiled LOD-zero shaders")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_early_depth,true,"EdgeOfTime/Deko3d","Early depth for verified shaders only when neither depth nor stencil can be written")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
#ifdef EOT_DEKO_ULTIMATE
REXCVAR_DEFINE_BOOL(eot_deko_draw_resolves,false,"EdgeOfTime/Deko3d",
                   "Draw matching 8-bit, single-sample colour resolves with a texel-load shader")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_tracked_barriers,true,"EdgeOfTime/Deko3d",
                   "Use Ultimate Plume's per-image read, write and cache invalidation tracking")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_tiled_cache,false,"EdgeOfTime/Deko3d",
                   "Enable Maxwell hardware tiled caching (binning) on deko3d")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_10bit_rt,true,"EdgeOfTime/Deko3d",
                   "Map k_2_10_10_10 render targets and resolves to native 32-bit R10G10B10A2_UNORM")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_srgb8_tex,true,"EdgeOfTime/Deko3d",
                   "Use hardware R8G8B8A8_UNORM_SRGB views for gamma-signed 8-bit guest textures")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_cached_commands,true,"EdgeOfTime/Deko3d",
                   "Record deko3d command lists in CPU-cached memory cleaned on submit")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_uncompressed_swapchain,true,"EdgeOfTime/Deko3d",
                   "Allocate uncompressed swapchain images to skip full-screen present decompression")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_per_slot_spec,true,"EdgeOfTime/Deko3d",
                   "Specialize pixel shaders per texture slot bias/gamma and boolean flags")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_deko_async_spec,true,"EdgeOfTime/Deko3d",
                   "Compile unpredicted per-slot/boolean variants asynchronously on core 2 with generic fallback")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
#endif
REXCVAR_DEFINE_BOOL(eot_switch_present_recovery,true,"EdgeOfTime/Switch","Retry current-frame presentation after a recoverable window error")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_pipeline_cache,true,"EdgeOfTime/Switch","Retain observed native pipeline records")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_prewarm,true,"EdgeOfTime/Switch","Prewarm observed native pipelines within the startup budget")
 .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
namespace eot::nx::deko {
bool QueryTableEnabled(){return REXCVAR_GET(eot_deko_query_table);}
namespace {
// Explicit shutdown joins this process-lifetime writer after Video::Shutdown.
PsoRecordWriter& Writer(){static auto* value=new PsoRecordWriter([](const std::string& error){EOT_WARN("[deko_cache] {}",error);});return *value;}
#ifdef EOT_DEKO_ULTIMATE
std::atomic<uint64_t> draw_resolves{0};
std::atomic<ZstdDkshCache*> global_zstd_cache{nullptr};
#endif
}
void StopRecordWriter(){Writer().Stop();}
bool EarlyDepthEnabled(){return REXCVAR_GET(eot_deko_early_depth);}
#ifdef EOT_DEKO_ULTIMATE
void SetGlobalZstdCache(ZstdDkshCache* cache) {
    global_zstd_cache.store(cache, std::memory_order_release);
}
bool DrawResolvesEnabled() {
    return REXCVAR_GET(eot_deko_draw_resolves) && !REXCVAR_GET(eot_deko_conservative);
}
void NoteDrawResolve() {
    draw_resolves.fetch_add(1, std::memory_order_relaxed);
}
bool Format10BitEnabled() {
    return REXCVAR_GET(eot_deko_10bit_rt) && !REXCVAR_GET(eot_deko_conservative);
}
bool Srgb8TextureEnabled() {
    return REXCVAR_GET(eot_deko_srgb8_tex) && !REXCVAR_GET(eot_deko_conservative);
}
bool PerSlotSpecEnabled() {
    return REXCVAR_GET(eot_deko_per_slot_spec) && !REXCVAR_GET(eot_deko_conservative);
}
bool AsyncSpecEnabled() {
    return REXCVAR_GET(eot_deko_async_spec) && !REXCVAR_GET(eot_deko_conservative);
}
#endif
void ConfigureBackend(){
    const bool conservative=REXCVAR_GET(eot_deko_conservative);
    plume::Deko3DOptions options;
    options.uamFlags=1471;options.compileCore=2;options.compilePriority=0x3b;
    options.depthCompression=!conservative;options.zcull=!conservative;
    options.mergeBarriers=!conservative;options.leanBarriers=!conservative;
    options.shaderStageBinds=REXCVAR_GET(eot_deko_stage_binds);
#ifdef EOT_DEKO_ULTIMATE
    options.sameTargetsKept=!conservative;
    options.leanBarrierSkip=!conservative;
    // Port 250 (Blur bisect): copyRunBarriers off for correctness.
    options.copyRunBarriers=false;
    options.vsInputMask=!conservative;
    options.dataOnlyInvalidate=!conservative;
    options.readbackMerge=!conservative;
    options.tiledCache=!conservative && REXCVAR_GET(eot_deko_tiled_cache);
    options.swapchainCompression=conservative || !REXCVAR_GET(eot_deko_uncompressed_swapchain);
    options.cachedCommands=!conservative && REXCVAR_GET(eot_deko_cached_commands);
    options.blendWordsNeeded=!conservative;
    options.srgbRegisterKept=!conservative;
    options.preciseStencilWrite=!conservative;
    options.vtxStateChecked=!conservative;
    options.vtxSlotBound=!conservative;
    options.asyncVariants=AsyncSpecEnabled();
    options.backgroundCompileShare=25;
    options.asyncCacheReads=false;
    options.compileLendDrawOnly=true;
    options.compileRecheck=true;
    const bool trackImages = !conservative && REXCVAR_GET(eot_deko_tracked_barriers);
    options.trackedImageInvalidate = trackImages;
    options.trackedTargetWait = trackImages;
    options.trackedReadWait = trackImages;
    options.alphaToCoverageDither=false;
    // Dev7's combat profile reached 3185/3189 MiB. Allocate image chunks on demand.
    plume::Deko3DSetImageSpareChunk(false);
    EOT_INFO("[deko_boot] Renut Ultimate Base (Port 757) SDK and Plume; target deduplication={}",!conservative);
    EOT_INFO("[deko_renut_gpu] draw_resolves={} tracked_barriers={} tiled_cache={} cached_cmd={} uncomp_swap={} rt10={} srgb8={} per_slot={} async_spec={} compile_recheck={}",
        DrawResolvesEnabled(), trackImages, options.tiledCache, options.cachedCommands,
        !options.swapchainCompression, Format10BitEnabled(), Srgb8TextureEnabled(),
        PerSlotSpecEnabled(), options.asyncVariants, options.compileRecheck);
#endif
    plume::Deko3DSetOptions(options);plume::Deko3DSetSwapChainSize(1280,720);
    plume::SetDeko3DLogCallback([](const char* message){EOT_INFO("[deko] {}",message);});
    EOT_INFO("[deko_boot] flags=1471 conservative={} (depth compression, Zcull, merged/lean barriers)",conservative);
    EOT_INFO("[deko_boot] per-stage shader binds={}",options.shaderStageBinds);
}
}
#ifdef EOT_DEKO_ULTIMATE
namespace eot::nx::deko {
namespace {
std::atomic<uint64_t> g_dsp_fast[2]{};
std::atomic<uint64_t> g_dsp_fallback[2]{};
std::atomic<uint64_t> g_dsp_inplace_out4[2]{};
std::atomic<uint64_t> g_dsp_inplace_in6[2]{};
std::atomic<double> g_perf_wall_ms{0.0};
std::atomic<double> g_perf_gpu_ms{0.0};
std::atomic<double> g_perf_cap_ms{0.0};
std::atomic<double> g_perf_draw_ms{0.0};
}  // namespace
void NoteLivePerf(double wall_ms, double gpu_ms, double cap_ms, double draw_ms) {
    g_perf_wall_ms.store(wall_ms, std::memory_order_relaxed);
    g_perf_gpu_ms.store(gpu_ms, std::memory_order_relaxed);
    g_perf_cap_ms.store(cap_ms, std::memory_order_relaxed);
    g_perf_draw_ms.store(draw_ms, std::memory_order_relaxed);
}
LivePerfSnapshot GetLivePerf() {
    return LivePerfSnapshot{
        g_perf_wall_ms.load(std::memory_order_relaxed),
        g_perf_gpu_ms.load(std::memory_order_relaxed),
        g_perf_cap_ms.load(std::memory_order_relaxed),
        g_perf_draw_ms.load(std::memory_order_relaxed),
    };
}
}  // namespace eot::nx::deko

extern "C" void EotDspNoteCall(int kind, int fast, int in_place_out4, int in_place_in6) {
    if (kind < 0 || kind >= 2) return;
    const uint64_t n = fast
        ? eot::nx::deko::g_dsp_fast[kind].fetch_add(1, std::memory_order_relaxed) + 1
        : eot::nx::deko::g_dsp_fallback[kind].fetch_add(1, std::memory_order_relaxed) + 1;
    if (fast && in_place_out4) eot::nx::deko::g_dsp_inplace_out4[kind].fetch_add(1, std::memory_order_relaxed);
    if (fast && in_place_in6) eot::nx::deko::g_dsp_inplace_in6[kind].fetch_add(1, std::memory_order_relaxed);
    if (n == 1 || (n & 0x3FFFu) == 0) {
        EOT_INFO("[deko_dsp] {}: fast={} fallback={} inplace_out4={} inplace_in6={}",
                 kind == 0 ? "mono(822DE7A0)" : "stereo(822E0598)",
                 eot::nx::deko::g_dsp_fast[kind].load(std::memory_order_relaxed),
                 eot::nx::deko::g_dsp_fallback[kind].load(std::memory_order_relaxed),
                 eot::nx::deko::g_dsp_inplace_out4[kind].load(std::memory_order_relaxed),
                 eot::nx::deko::g_dsp_inplace_in6[kind].load(std::memory_order_relaxed));
    }
}
#endif

namespace eot::nx {
bool PresentRecoveryEnabled(){return REXCVAR_GET(eot_switch_present_recovery);}
bool PipelineCacheEnabled(){return REXCVAR_GET(eot_switch_pipeline_cache);}
bool PipelinePrewarmEnabled(){return REXCVAR_GET(eot_switch_prewarm);}
std::string ObservedPipelineName(){return "pipelines-deko-observed.csv";}
void QueuePipelineRecords(const std::string& path,const std::string& header,std::vector<std::string>& rows){
    if(!deko::Writer().Queue(path,header,rows)){EOT_WARN("[deko_cache] observed record queue unavailable/full");rows.clear();}
}
void GraphicsLibrariesBeginGameplay(){}
void ReportGraphicsLibraries(){}
void LogGpuMemory(plume::RenderDevice*,const char* reason){
    const auto& stats=plume::GetDeko3DStats();
    EOT_INFO("[deko_memory] {}: image={} buffer={} code={} command={} GLSL={} bytes",reason,
        stats.imageBytes.load(),stats.bufferBytes.load(),stats.codeBytes.load(),stats.commandBytes.load(),
        deko::LazyGlsl::ResidentBytes());
    EOT_INFO("[deko_shaders] {}: compiles={} compile_ms={} archive_hits={} failures={}",reason,
        stats.shaderCompiles.load(),stats.shaderCompileNs.load()/1000000,
        stats.shaderCacheHits.load(),stats.shaderCompileFailures.load());
    EOT_INFO("[deko_work] {}: pipeline_binds={} state_binds={} barriers primitives={} fragments={} full={} image_invalidate={}",reason,
        stats.pipelineBinds.load(),stats.stateBinds.load(),stats.barriersPrimitives.load(),stats.barriersFragments.load(),
        stats.barriersFull.load(),stats.barriersImageInvalidate.load());
#ifdef EOT_DEKO_ULTIMATE
    // Ultimate GPU round counter IDs correspond to the three tracking options above.
    EOT_INFO("[deko_renut_gpu] {}: colour_resolve_draws={} cache_drops_skipped={} target_waits_skipped={} read_waits_skipped={}",
        reason, deko::draw_resolves.load(std::memory_order_relaxed), stats.sasrtRound[42].load(std::memory_order_relaxed),
        stats.sasrtRound[43].load(std::memory_order_relaxed), stats.sasrtRound[44].load(std::memory_order_relaxed));
    if (auto* zc = deko::global_zstd_cache.load(std::memory_order_acquire)) {
        EOT_INFO("[deko_spec_cache] {}: packed={} dict={}B unpacked={} ({:.2f} MB in {:.1f} ms) live_hits={} live_stores={} failed={}",
            reason, zc->PackedCount(), zc->DictBytes(), zc->UnpackedRecords(),
            double(zc->UnpackedBytes()) / 1048576.0, double(zc->UnpackedUs()) / 1000.0,
            zc->LiveHits(), zc->LiveStores(), zc->FailedRecords());
    }
#endif
}
}
