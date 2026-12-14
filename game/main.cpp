// SPDX-License-Identifier: GPL-3.0-or-later
// Disc-version bootstrap. No title-update addresses or native renderer hooks.
#include "eot_disc_audit_init.h"
#include <rex/cvar.h>
#include <rex/filesystem.h>
#include <rex/rex_app.h>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <system_error>
#if defined(_WIN32)
#include <windows.h>
#include <chrono>
#include <thread>
#include <rex/system/interfaces/graphics.h>
#include <rex/ui/presenter.h>
#endif

#if defined(__SWITCH__)
REXCVAR_DEFINE_BOOL(switch_profile_stacks, false, "EOT diagnostics",
                    "Enable the SDK's intrusive CPU stack sampler")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(switch_profile_report, true, "EOT diagnostics",
                    "Write the SDK's passive ten-second performance report")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
#endif

class EotBootApp final : public rex::ReXApp {
 public:
  using ReXApp::ReXApp;
  static std::unique_ptr<rex::ui::WindowedApp> Create(rex::ui::WindowedAppContext& ctx) {
    return std::unique_ptr<EotBootApp>(new EotBootApp(ctx, "eot_boot", PPCImageConfig));
  }
#if defined(__SWITCH__)
  std::string_view BuiltInConfig() const override {
    return R"(gpu_plugin = "xenos"
log_level = "info"
log_to_file = true
audio_mute = true
eot_gpu_poll_yield = true
eot_gpu_poll_sleep_us = 200
switch_profile_stacks = true
switch_profile_report = true
present_wait_acquisition_in_cpu = true
vulkan_pipeline_creation_threads = 1
asset_pack = false
asset_pack_build = false
)";
  }
#endif
  void OnPostInitLogging() override {
    rex::cvar::SetFlagByName("gpu_plugin", "xenos");
    REXLOG_INFO("EOT boot 0.3.2: original disc 0.0.0.2, entry 0x8224B2A0, static PPC recompilation");
    REXLOG_INFO("Bootstrap uses reference Xenos GPU; native EOT renderer hooks are not active yet");
    REXLOG_INFO("EOT disc GPU poll yield: {}, sleep={} us (original progress/recovery checks preserved)",
                rex::cvar::GetFlagByName("eot_gpu_poll_yield"),
                rex::cvar::GetFlagByName("eot_gpu_poll_sleep_us"));
#if defined(__SWITCH__)
    REXLOG_INFO("EOT bounded CPU diagnostics: stacks={}, 10 ms interval, 30 s window after SDK warmup",
                REXCVAR_GET(switch_profile_stacks));
#endif
  }
  void OnPostSetup() override {
#if defined(_WIN32)
    if (std::getenv("EOT_BOOT_MINIMIZED")) {
      EnumWindows([](HWND handle, LPARAM) -> BOOL {
        DWORD process = 0;
        GetWindowThreadProcessId(handle, &process);
        if (process == GetCurrentProcessId()) ShowWindow(handle, SW_MINIMIZE);
        return TRUE;
      }, 0);
    }
#endif
  }
  void OnConfigurePaths(rex::PathConfig& paths) override {
    const auto folder = rex::filesystem::GetExecutableFolder();
    std::error_code ec;
    if (paths.game_data_root.empty()) {
      for (auto candidate = folder; !candidate.empty(); candidate = candidate.parent_path()) {
        for (const auto& sub : {std::filesystem::path("game_root"),
                               std::filesystem::path("assets") / "game_root"}) {
          auto pack = candidate / sub; pack += ".nxpack";
          if (std::filesystem::is_regular_file(candidate / sub / "Default.xex", ec) ||
              std::filesystem::is_regular_file(pack, ec)) {
            paths.game_data_root = candidate / sub;
            break;
          }
        }
        if (!paths.game_data_root.empty() || candidate == candidate.parent_path()) break;
      }
    }
    paths.user_data_root = folder / "user";
    paths.cache_root = folder / "cache";
    paths.update_data_root.clear();
  }
  void OnPostLoadXexImage() override {
    REXLOG_INFO("EOT main XEX mapped: base {:08X}, size {:08X}",
                PPCImageConfig.image_base, PPCImageConfig.image_size);
    const char* path = std::getenv("EOT_DUMP_IMAGE");
    if (!path || !runtime() || !runtime()->memory()) return;
    const uint8_t* data = runtime()->memory()->TranslateVirtual<const uint8_t*>(PPCImageConfig.image_base);
    if (auto* f = std::fopen(path, "wb")) {
      const auto written = std::fwrite(data, 1, PPCImageConfig.image_size, f);
      std::fclose(f);
      REXLOG_INFO("EOT image dump: {} bytes at {}", written, path);
    }
  }
#if defined(_WIN32)
  // Capture only the game's offscreen GPU image. No desktop/window scraping.
  // Used by the bounded PC baseline runner while the app stays minimized.
  void OnPostLaunchModule(rex::system::XThread*) override {
    const char* destination = std::getenv("EOT_CAPTURE_DIR");
    if (!destination) return;
    const std::filesystem::path folder(destination);
    std::filesystem::create_directories(folder);
    capture_thread_ = std::jthread([this, folder](std::stop_token stop) {
      for (int shot = 1; shot <= 4; ++shot) {
        for (int tick = 0; tick < 100; ++tick) {
          if (stop.stop_requested()) return;
          std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }
        auto* gpu = runtime() ? runtime()->graphics_system() : nullptr;
        auto* presenter = gpu ? gpu->presenter() : nullptr;
        rex::ui::RawImage image;
        if (!presenter || !presenter->CaptureGuestOutput(image)) {
          REXLOG_INFO("EOT PC GPU capture {}: no guest output available", shot);
          continue;
        }
        const auto path = folder / ("guest-" + std::to_string(shot * 10) + "s.ppm");
        if (auto* file = std::fopen(path.string().c_str(), "wb")) {
          std::fprintf(file, "P6\n%u %u\n255\n", image.width, image.height);
          for (uint32_t y = 0; y < image.height; ++y) {
            for (uint32_t x = 0; x < image.width; ++x)
              std::fwrite(image.data.data() + y * image.stride + x * 4, 1, 3, file);
          }
          std::fclose(file);
          REXLOG_INFO("EOT PC GPU capture {}: {}x{} saved", shot, image.width, image.height);
        }
      }
    });
  }
  void OnShutdown() override {
    capture_thread_.request_stop();
    if (capture_thread_.joinable()) capture_thread_.join();
  }
#endif
  void OnWindowFocusChanged(bool focused) override {
    REXLOG_INFO("EOT window focus: {}", focused ? "gained" : "lost");
  }
  void OnPreLaunchModule() override {
    REXLOG_INFO("EOT entering recompiled guest entry point; menu/gameplay success requires visual confirmation");
  }
#if defined(_WIN32)
 private:
  std::jthread capture_thread_;
#endif
};
REX_DEFINE_APP(eot_boot, EotBootApp::Create)
