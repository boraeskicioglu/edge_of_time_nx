// SPDX-License-Identifier: GPL-3.0-or-later
#include "eot_disc_audit_init.h"
#include <rex/cvar.h>
#include <rex/audio/flags.h>
#include <rex/filesystem.h>
#include <rex/rex_app.h>
#include "core/logging.h"
#include "gpu/device.h"
#include "gpu/settings.h"
#include "zcull_policy.h"
#include "shader_uniforms.h"
#include "boot_progress.h"
#include "renderer_options.h"
#include "pipeline_cache.h"
#include "graphics_libraries.h"
#include <plume_vulkan.h>
#include "gpu/pipeline/pipeline_cache.h"
#include "gpu/imgui_overlay.h"
#include "gpu/shaders/guest_shaders.h"
#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <thread>

// SDK profiler reads these by name; without registered cvars the old TOML
// keys were ignored and every device report said "Stack sampling: disabled".
REXCVAR_DEFINE_BOOL(switch_profile_stacks, false, "EdgeOfTime/Diagnostics",
                   "Bounded CPU stack sampling after the first main scene")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(switch_profile_report, true, "EdgeOfTime/Diagnostics",
                   "Passive Switch CPU, clock and audio counters")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);

class EotNativeApp final : public rex::ReXApp {
 public:
  using ReXApp::ReXApp;
  static std::unique_ptr<rex::ui::WindowedApp> Create(rex::ui::WindowedAppContext& ctx) {
    return std::unique_ptr<EotNativeApp>(new EotNativeApp(ctx,"eot_native_boot",PPCImageConfig));
  }
  std::string_view BuiltInConfig() const override {
    return R"(gpu_plugin = ""
log_level = "info"
log_to_file = true
audio_mute = false
asset_pack = false
asset_pack_build = false
eot_resolution = "720p"
eot_render_scale = 1.0
eot_fps_limit = 30
eot_vsync = true
eot_msaa = 0
eot_switch_gpu_categories = false
eot_switch_gpu_reset_used = true
eot_switch_zcull = true
eot_switch_shader_ubo = true
eot_switch_precise_barriers = true
eot_switch_compact_heap = true
eot_switch_fps_counter = true
eot_switch_anisotropy_cap = 4
eot_switch_pipeline_libraries = true
eot_switch_postprocess_specialization = true
eot_switch_pixel_specialization = false
eot_switch_camera_scale = 1.0
eot_aspect_ratio = "16:9"
eot_diag = 1
eot_record = false
eot_perf_frames = 60
eot_vram_report_seconds = 15
switch_profile_stacks = false
switch_profile_report = true
)";
  }
  void OnPostInitLogging() override {
    rex::cvar::SetFlagByName("gpu_plugin","");
    EOT_INFO("EOT native boot 0.4.20: original disc, Plume/NVK renderer, no Xenos GPU emulation");
    EOT_INFO("[native_boot] GPU allocator: shared SDK VMA 3.3.0 (single implementation)");
    EOT_INFO("Experimental native boot: menu, Lite performance and image correctness require device verification");
  }
  void OnPreSetup(rex::RuntimeConfig& config) override {
    config.graphics.reset();
    config.gpu_plugin.clear();
  }
  std::unique_ptr<rex::ui::ImmediateDrawer> OnCreateImmediateDrawer() override {
    return eot::gpu::CreateOverlayDrawer();
  }
  void OnConfigurePaths(rex::PathConfig& paths) override {
    const auto folder=rex::filesystem::GetExecutableFolder();
    std::error_code ec;
    if(paths.game_data_root.empty()) {
      for(auto candidate=folder; !candidate.empty(); candidate=candidate.parent_path()) {
        for(const auto& sub:{std::filesystem::path("game_root"),std::filesystem::path("assets")/"game_root"}) {
          if(std::filesystem::is_regular_file(candidate/sub/"Default.xex",ec)) {
            paths.game_data_root=candidate/sub; break;
          }
        }
        if(!paths.game_data_root.empty() || candidate==candidate.parent_path()) break;
      }
    }
    paths.user_data_root=folder/"user";
    paths.cache_root=folder/"cache-native";
    paths.update_data_root.clear();
  }
  void OnPreLaunchModule() override {
    if(runtime()->graphics_system()) {
      EOT_CRITICAL("Native headless-ring overrides require GPU emulation to be disabled");
      app_context().QuitFromUIThread();
      std::exit(1);
    }
    EOT_INFO("[nx_config] resolution={} render_scale={} msaa={} zcull={} pip={} shadow_size={} anisotropy={} fps_cap={} vsync={} audio_mute={} shader_ubo={}",
             eot::gpu::Settings::Resolution(), eot::gpu::Settings::RenderScale(),
             eot::gpu::Settings::Msaa(), eot::nx::ZcullEnabled(),
             eot::gpu::Settings::PipScalePercent(), eot::gpu::Settings::ShadowMapSize(),
             eot::gpu::Settings::Anisotropy(), eot::gpu::Settings::FpsLimit(), eot::gpu::Settings::Vsync(), REXCVAR_GET(audio_mute), eot::nx::ShaderUniformEnabled());
    eot::nx::InitRendererOptions();
    EOT_INFO("[nx_gpu_budget] shadow tile={} atlas={} (512 explicit; auto scaling unchanged)",
             eot::gpu::ScaleDimBy(1024, eot::gpu::ShadowMapTargetScale()),
             eot::gpu::ScaleDimBy(2048, eot::gpu::ShadowMapTargetScale()));
    EOT_INFO("[native_boot] initializing complete guest shader cache");
    rex::FlushLogging();
    const bool shaders_ready = eot::gpu::GuestShadersInit();
    if(shaders_ready) {
      EOT_INFO("[native_boot] shader cache initialized; creating native Vulkan device and render worker");
      rex::FlushLogging();
    }
    if(!shaders_ready || !eot::gpu::Video::CreateHostDevice(window())) {
      EOT_CRITICAL("Native renderer initialization failed; guest launch aborted");
      eot::gpu::Video::BeginShutdown();
      eot::gpu::Video::Shutdown();
      std::exit(1);
    }
    eot::nx::BeginBootProgress();
    eot::gpu::PsoCachePrecache();
    eot::nx::EndBootProgress();
    eot::nx::GraphicsLibrariesBeginGameplay();
    EOT_INFO("Native renderer and complete 14398-shader cache ready; entering real recompiled guest");
    rex::FlushLogging();
  }
  void OnPostLaunchModule(rex::system::XThread*) override {
    stats_=std::jthread([](std::stop_token stop) {
      uint64_t before=0;
      auto last=std::chrono::steady_clock::now();
      while(!stop.stop_requested()) {
        for(int tick=0; tick<100 && !stop.stop_requested(); ++tick)
          std::this_thread::sleep_for(std::chrono::milliseconds(100));
        if(stop.stop_requested()) break;
        auto& s=eot::gpu::state();
        uint64_t frames;
        { std::lock_guard lock(s.mutex); frames=s.guest_frames; }
        const auto now=std::chrono::steady_clock::now();
        const double secs=std::chrono::duration<double>(now-last).count();
        EOT_INFO("[native_frames] {} guest frames; {:.2f} frames/s over {:.1f} s (visual result must be checked)",frames,(frames-before)/secs,secs);
        before=frames; last=now;
      }
    });
  }
  void OnWindowFocusChanged(bool focused) override {
    EOT_INFO("Native window focus: {}",focused ? "gained" : "lost");
  }
  void OnShutdown() override {
    stats_.request_stop();
    eot::gpu::Video::BeginShutdown();
    if(stats_.joinable()) stats_.join();
    eot::gpu::Video::Shutdown();
    if(auto* device=eot::gpu::Video::HostDevice())
      eot::nx::ShutdownPipelineCache(static_cast<plume::VulkanDevice*>(device)->vk);
  }
 private:
  std::jthread stats_;
};
REX_DEFINE_APP(eot_native_boot,EotNativeApp::Create)
