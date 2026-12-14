// SPDX-License-Identifier: GPL-3.0-or-later
#include "renderer_options.h"
#include "gpu_workload.h"
#include "graphics_libraries.h"
#include "pixel_specialization.h"
#include "postprocess_specialization.h"
#include "core/logging.h"
#include <rex/cvar.h>
#include <atomic>
extern "C" void RexSwitchPerfCount(unsigned id);
REXCVAR_DEFINE_BOOL(eot_switch_postprocess_specialization, true, "EdgeOfTime/Switch", "Compile the exact captured postprocess effect flags into its pipeline")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_pixel_specialization, false, "EdgeOfTime/Switch", "Experimental output conversion specialization; reference bytecode by default")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_pipeline_libraries, true, "EdgeOfTime/Switch", "Reuse graphics pipeline library parts to reduce first-use compilation")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_DOUBLE(eot_switch_camera_scale, 1.0, "EdgeOfTime/Switch", "Additional scale for secondary texture cameras; main scene unchanged")
    .range(0.5,1.0).lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_precise_barriers, true, "EdgeOfTime/Switch", "Layout-specific image barrier accesses")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(eot_switch_compact_heap, true, "EdgeOfTime/Switch", "16384 texture descriptors in a 64 KiB hardware constant bank")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_INT32(eot_switch_anisotropy_cap, 4, "EdgeOfTime/Switch", "Maximum anisotropic texture samples for handheld rendering")
    .range(1,16).lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
namespace eot::nx {
namespace {
bool precise_enabled=false;std::uint32_t capacity=32768,aniso_cap=16;
float camera_scale=1.0f;
bool pixel_specialization=false;
bool postprocess_specialization=false;
std::atomic<std::uint64_t> barriers{0},narrowed{0};
std::atomic<std::uint32_t> high_water{0};
}
void InitRendererOptions() {
    precise_enabled=REXCVAR_GET(eot_switch_precise_barriers);
    capacity=REXCVAR_GET(eot_switch_compact_heap)?16384u:32768u;
    aniso_cap=static_cast<std::uint32_t>(REXCVAR_GET(eot_switch_anisotropy_cap));
    camera_scale=static_cast<float>(REXCVAR_GET(eot_switch_camera_scale));
    pixel_specialization=REXCVAR_GET(eot_switch_pixel_specialization);
    postprocess_specialization=REXCVAR_GET(eot_switch_postprocess_specialization);
    EOT_INFO("[nx_postprocess] enabled={} effect_flags_preserved=true shader=9613feebc54f4ee4",postprocess_specialization);
    EOT_INFO("[nx_pixel] float_output_specialization={} shared_flags_fallback=true",pixel_specialization);
    EOT_INFO("[nx_camera] secondary_scale={} main_scene_scale_unchanged=true",camera_scale);
    EOT_INFO("[nx_sampler] anisotropy_cap={} (1 disables AF; 16 reference)",aniso_cap);
    EOT_INFO("[nx_renderer] precise_image_barriers={} texture_capacity={} descriptor_bytes={}",precise_enabled,capacity,capacity*4);
}
bool PreciseImageBarriersEnabled(){return precise_enabled;}
std::uint32_t TextureDescriptorCount(){return capacity;}
std::uint32_t AnisotropyCap(){return aniso_cap;}
float SecondaryCameraScale(){return camera_scale;}
bool PixelSpecializationEnabled(){return pixel_specialization;}
bool PostprocessSpecializationEnabled(){return postprocess_specialization;}
bool GraphicsLibrariesEnabled(){return REXCVAR_GET(eot_switch_pipeline_libraries);}
void NoteTextureDescriptor(std::uint32_t slot){
    auto old=high_water.load(std::memory_order_relaxed);
    while(old<slot+1&&!high_water.compare_exchange_weak(old,slot+1,std::memory_order_relaxed)){}
}
void NoteImageBarrier(bool precise){barriers.fetch_add(1,std::memory_order_relaxed);if(precise)narrowed.fetch_add(1,std::memory_order_relaxed);}
void RendererPresented(){
    RexSwitchPerfCount(0); // SDK CPU report/SaltyNX: successful native presents.
    static std::uint32_t frames=0;
    if(++frames%300)return;
    ReportMainSceneDraws();
    ReportGraphicsLibraries();
    const auto post=PostprocessStatistics();
    EOT_INFO("[nx_postprocess] modules={} flag_sites={} selections={} last_flags={:#x}",post.modules,post.sites,post.selections,post.last_flags);
    const auto pixels=PixelSpecializationStatistics();
    EOT_INFO("[nx_pixel] modules={} flag_sites={} float_pipelines={}",pixels.modules,pixels.sites,pixels.float_pipelines);
    const auto total=barriers.exchange(0,std::memory_order_relaxed);
    const auto exact=narrowed.exchange(0,std::memory_order_relaxed);
    EOT_INFO("[nx_renderer] 300 presents: image_barriers={} narrowed={} conservative={} texture_high_water={}/{}",
             total,exact,total-exact,high_water.load(std::memory_order_relaxed),capacity);
}
}
