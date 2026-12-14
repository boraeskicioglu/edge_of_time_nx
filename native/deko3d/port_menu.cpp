// SPDX-License-Identifier: GPL-3.0-or-later
#include "port_menu.h"
#include "port_menu_core.h"
#include "game_support.h"
#include "fps_overlay.h"
#include "core/logging.h"
#include "gpu/settings.h"

#include <rex/cvar.h>
#include <rex/ui/imgui_dialog.h>
#include <rex/ui/imgui_drawer.h>
#include <imgui.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>

REXCVAR_DEFINE_STRING(eot_port_menu_combo, "lr_minus", "EdgeOfTime/Switch",
                      "Button shortcut that opens the in-game Port Menu (lr_minus or minus)")
    .allowed({"lr_minus", "minus"});

namespace eot::nx::deko {

namespace {

PortMenuFilterState g_filter;
std::atomic<bool> g_last_blocked{false};
std::filesystem::path g_config_path;

void SyncComboFromCvar() {
  const std::string v = rex::cvar::GetFlagByName("eot_port_menu_combo");
  g_filter.combo.store(
      v == "minus" ? static_cast<int>(PortMenuCombo::kMinus)
                   : static_cast<int>(PortMenuCombo::kLRMinus),
      std::memory_order_relaxed);
}

void SyncGameInputBlock() {
  const bool want = g_filter.open.load(std::memory_order_acquire);
  if (g_last_blocked.exchange(want, std::memory_order_acq_rel) != want) {
    rex::ui::SetGameInputBlocked(want);
  }
}

bool GetBoolFlag(const char* name, bool def_val = false) {
  const std::string v = rex::cvar::GetFlagByName(name);
  if (v.empty()) return def_val;
  return v == "true" || v == "1";
}

int GetIntFlag(const char* name, int def_val = 0) {
  const std::string v = rex::cvar::GetFlagByName(name);
  if (v.empty()) return def_val;
  try {
    return std::stoi(v);
  } catch (...) {
    return def_val;
  }
}

double GetDoubleFlag(const char* name, double def_val = 0.0) {
  const std::string v = rex::cvar::GetFlagByName(name);
  if (v.empty()) return def_val;
  try {
    return std::stod(v);
  } catch (...) {
    return def_val;
  }
}

std::string GetStrFlag(const char* name, const char* def_val = "") {
  const std::string v = rex::cvar::GetFlagByName(name);
  return v.empty() ? std::string(def_val) : v;
}

std::string FmtFloat(double v, int prec = 2) {
  char buf[32];
  std::snprintf(buf, sizeof(buf), "%.*f", prec, v);
  return buf;
}

std::string QuoteToml(const std::string& s) {
  std::string out = "\"";
  for (char c : s) {
    if (c == '\\' || c == '"') out.push_back('\\');
    out.push_back(c);
  }
  out.push_back('"');
  return out;
}

// Editable restart-required staging state (mirrors TOML, saved on demand without mutating init-only CVars mid-frame).
struct PendingRestartSettings {
  bool loaded = false;
  int res_idx = 3;         // 0=480p, 1=540p, 2=native, 3=720p, 4=900p, 5=1080p
  float render_scale = 1.0f;
  bool tiled_cache = false;
  int shadow_size_idx = 1; // 0=256, 1=512, 2=1024
  bool rt10 = true;
  bool srgb8 = true;
  bool uncomp_swap = true;
  bool cached_cmd = true;
  bool handheld_460 = true;
  bool xma_wake_idle = true;
  bool striped_handles = true;
  bool direct_futex = true;
  int io_window_idx = 2;   // 0=256, 1=512, 2=1024
  bool profile_stacks = false;
  bool gpu_categories = false;
  bool record_gpu = false;
  bool dirty = false;

  static constexpr const char* kResValues[] = {"480p", "540p", "native", "720p", "900p", "1080p"};
  static constexpr const char* kResLabels[] = {
      "480p (854x480 - fastest)",
      "540p (960x540 - very fast)",
      "native (1120x632 - original 360)",
      "720p (1276x720 - Switch Lite)",
      "900p (1600x900 - docked)",
      "1080p (1920x1080 - docked)",
  };
  static constexpr int kShadowSizes[] = {256, 512, 1024};
  static constexpr int kIoWindows[] = {256, 512, 1024};

  void LoadFromCvars() {
    const std::string res = GetStrFlag("eot_resolution", "720p");
    res_idx = 3;
    for (int i = 0; i < 6; ++i) {
      if (res == kResValues[i]) { res_idx = i; break; }
    }
    render_scale = static_cast<float>(std::clamp(GetDoubleFlag("eot_render_scale", 1.0), 0.5, 2.0));
    tiled_cache = GetBoolFlag("eot_deko_tiled_cache", false);
    const int sh = GetIntFlag("eot_shadow_map_size", 512);
    shadow_size_idx = sh <= 256 ? 0 : (sh <= 512 ? 1 : 2);
    rt10 = GetBoolFlag("eot_deko_10bit_rt", true);
    srgb8 = GetBoolFlag("eot_deko_srgb8_tex", true);
    uncomp_swap = GetBoolFlag("eot_deko_uncompressed_swapchain", true);
    cached_cmd = GetBoolFlag("eot_deko_cached_commands", true);
    handheld_460 = GetBoolFlag("eot_deko_handheld_460", true);
    xma_wake_idle = GetBoolFlag("audio_xma_kick_wake_idle_only", true);
    striped_handles = GetBoolFlag("kernel_handle_lookup_striped", true);
    direct_futex = GetBoolFlag("kernel_critsec_direct_futex", true);
    const int iow = GetIntFlag("masseffect_io_window_kb", 1024);
    io_window_idx = iow <= 256 ? 0 : (iow <= 512 ? 1 : 2);
    profile_stacks = GetBoolFlag("switch_profile_stacks", false);
    gpu_categories = GetBoolFlag("eot_switch_gpu_categories", false);
    record_gpu = GetBoolFlag("eot_record", false);
    dirty = false;
    loaded = true;
  }
};

class PortMenuDialog final : public rex::ui::ImGuiDialog {
 public:
  explicit PortMenuDialog(rex::ui::ImGuiDrawer* drawer) : ImGuiDialog(drawer) {}

  bool WantsFrame() const override {
    return g_filter.open.load(std::memory_order_acquire);
  }

  void OnDraw(ImGuiIO& io) override {
    SyncComboFromCvar();
    SyncGameInputBlock();
    if (!g_filter.open.load(std::memory_order_acquire)) {
      was_open_ = false;
      return;
    }
    rex::ui::NoteGameInputBlockDrawn();
    if (!pending_.loaded)
      pending_.LoadFromCvars();

    const bool just_opened = !was_open_;
    was_open_ = true;

    // Style the Port Menu cleanly (dark Spider-Man crimson/slate palette, crisp borders, large touch targets).
    ImGui::PushStyleVar(ImGuiStyleVar_WindowRounding, 8.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 4.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(14.0f, 12.0f));
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(10.0f, 7.0f));
    ImGui::PushStyleColor(ImGuiCol_WindowBg, ImVec4(0.06f, 0.07f, 0.10f, 0.93f));
    ImGui::PushStyleColor(ImGuiCol_TitleBgActive, ImVec4(0.58f, 0.09f, 0.13f, 1.00f));
    ImGui::PushStyleColor(ImGuiCol_Border, ImVec4(0.75f, 0.16f, 0.20f, 0.85f));
    ImGui::PushStyleColor(ImGuiCol_Tab, ImVec4(0.16f, 0.18f, 0.24f, 0.95f));
    ImGui::PushStyleColor(ImGuiCol_TabHovered, ImVec4(0.68f, 0.14f, 0.18f, 0.95f));
    ImGui::PushStyleColor(ImGuiCol_TabActive, ImVec4(0.58f, 0.10f, 0.14f, 1.00f));
    ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.20f, 0.23f, 0.30f, 0.95f));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered, ImVec4(0.70f, 0.15f, 0.20f, 1.00f));
    ImGui::PushStyleColor(ImGuiCol_ButtonActive, ImVec4(0.82f, 0.20f, 0.24f, 1.00f));
    ImGui::PushStyleColor(ImGuiCol_FrameBg, ImVec4(0.14f, 0.16f, 0.22f, 0.95f));
    ImGui::PushStyleColor(ImGuiCol_FrameBgHovered, ImVec4(0.24f, 0.27f, 0.36f, 0.95f));
    ImGui::PushStyleColor(ImGuiCol_CheckMark, ImVec4(0.95f, 0.30f, 0.32f, 1.00f));
    ImGui::PushStyleColor(ImGuiCol_SliderGrab, ImVec4(0.85f, 0.22f, 0.26f, 1.00f));
    ImGui::PushStyleColor(ImGuiCol_Header, ImVec4(0.50f, 0.10f, 0.14f, 0.85f));
    ImGui::PushStyleColor(ImGuiCol_HeaderHovered, ImVec4(0.68f, 0.16f, 0.20f, 0.95f));

    const ImVec2 disp = io.DisplaySize;
    const float win_w = std::min(disp.x * 0.86f, 940.0f);
    const float win_h = std::min(disp.y * 0.88f, 620.0f);
    ImGui::SetNextWindowPos(ImVec2((disp.x - win_w) * 0.5f, (disp.y - win_h) * 0.5f), ImGuiCond_Always);
    ImGui::SetNextWindowSize(ImVec2(win_w, win_h), ImGuiCond_Always);
    if (just_opened) {
      ImGui::SetNextWindowFocus();
    }

    const ImGuiWindowFlags flags = ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove |
                                   ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoSavedSettings;
    if (ImGui::Begin("Spider-Man: Edge of Time NX - Port Menu (v1.0.0)", nullptr, flags)) {
      DrawPerfHeader();
      ImGui::Separator();

      const float footer_h = 54.0f;
      if (ImGui::BeginChild("##port_menu_body", ImVec2(0.0f, -footer_h), false)) {
        if (ImGui::BeginTabBar("##port_tabs")) {
          if (ImGui::BeginTabItem("Performance & GPU")) {
            DrawPerformanceTab();
            ImGui::EndTabItem();
          }
          if (ImGui::BeginTabItem("Display & HUD")) {
            DrawDisplayTab();
            ImGui::EndTabItem();
          }
          if (ImGui::BeginTabItem("Controls & System")) {
            DrawSystemTab();
            ImGui::EndTabItem();
          }
          ImGui::EndTabBar();
        }
      }
      ImGui::EndChild();

      ImGui::Separator();
      DrawFooterBar();
    }
    ImGui::End();

    ImGui::PopStyleColor(15);
    ImGui::PopStyleVar(4);
    SyncGameInputBlock();
  }

 private:
  void DrawPerfHeader() {
    const int tenths = eot::nx::LiveFpsTenths();
    const auto perf = GetLivePerf();
    const u32 rw = eot::gpu::InternalRenderWidth();
    const u32 rh = eot::gpu::InternalRenderHeight();
    const char* bound = "";
    if (perf.wall_ms > 35.0 && perf.gpu_ms > 0.0) {
      bound = (perf.gpu_ms < perf.wall_ms - 8.0) ? " [CPU-bound]" : " [GPU-bound]";
    } else if (perf.wall_ms > 0.0) {
      bound = " [Target]";
    }
    char buf[240];
    if (tenths >= 0) {
      std::snprintf(buf, sizeof(buf),
                    "FPS: %d.%d  |  GPU: %.1f ms  |  CPU cap/draw: %.1f/%.1f ms%s  |  Render: %ux%u",
                    tenths / 10, tenths % 10, perf.gpu_ms, perf.cap_ms, perf.draw_ms, bound, rw, rh);
    } else {
      std::snprintf(buf, sizeof(buf),
                    "Active Render: %ux%u  |  Navigate: D-Pad / Stick / Touch  |  Toggle: L+R+-",
                    rw, rh);
    }
    ImGui::TextColored(ImVec4(0.95f, 0.86f, 0.50f, 1.0f), "%s", buf);
  }

  void DrawPerformanceTab() {
    ImGui::TextColored(ImVec4(0.45f, 0.92f, 0.55f, 1.0f), "LIVE SETTINGS (Applied Immediately)");
    ImGui::Spacing();

    // FPS Limit
    static constexpr int kFpsVals[] = {30, 40, 60, 0};
    static constexpr const char* kFpsLabels[] = {"30 FPS (Recommended)", "40 FPS", "60 FPS", "Uncapped (0)"};
    int cur_fps = GetIntFlag("eot_fps_limit", 30);
    int fps_idx = 0;
    for (int i = 0; i < 4; ++i) if (kFpsVals[i] == cur_fps) { fps_idx = i; break; }
    if (ImGui::Combo("FPS Limit", &fps_idx, kFpsLabels, 4)) {
      rex::cvar::SetFlagByName("eot_fps_limit", std::to_string(kFpsVals[fps_idx]));
    }

    auto live_bool = [](const char* label, const char* cvar) {
      bool v = GetBoolFlag(cvar, true);
      if (ImGui::Checkbox(label, &v)) {
        rex::cvar::SetFlagByName(cvar, v ? "true" : "false");
      }
    };

    live_bool("VSync", "eot_vsync");
    ImGui::SameLine(340.0f);
    live_bool("Bloom", "eot_bloom");

    live_bool("Depth of Field", "eot_depth_of_field");
    ImGui::SameLine(340.0f);
    live_bool("Motion Blur", "eot_motion_blur");

    live_bool("Color Grading", "eot_color_grading");
    ImGui::SameLine(340.0f);
    live_bool("Glass / Reflection Refresh", "eot_scene_copy_refresh");

    live_bool("v4 Per-Slot Shader Spec", "eot_deko_per_slot_spec");
    ImGui::SameLine(340.0f);
    live_bool("Async Shader Compile", "eot_deko_async_spec");

    // Anisotropy
    static constexpr int kAfVals[] = {0, 2, 4, 8, 16};
    static constexpr const char* kAfLabels[] = {"Off (1x)", "2x", "4x (Default)", "8x", "16x"};
    int cur_af = GetIntFlag("eot_anisotropy", 4);
    int af_idx = 2;
    for (int i = 0; i < 5; ++i) if (cur_af <= kAfVals[i]) { af_idx = i; break; }
    if (ImGui::Combo("Anisotropic Filtering", &af_idx, kAfLabels, 5)) {
      const std::string s = std::to_string(kAfVals[af_idx]);
      rex::cvar::SetFlagByName("eot_anisotropy", s);
      rex::cvar::SetFlagByName("eot_switch_anisotropy_cap", std::to_string(std::max(1, kAfVals[af_idx])));
    }

    // Shadow cascades
    static constexpr const char* kCascLabels[] = {"Auto (0)", "1 Cascade (Fastest)", "2 Cascades", "3 Cascades"};
    int casc = std::clamp(GetIntFlag("eot_shadow_cascades", 0), 0, 3);
    if (ImGui::Combo("Shadow Cascades", &casc, kCascLabels, 4)) {
      rex::cvar::SetFlagByName("eot_shadow_cascades", std::to_string(casc));
    }

    float sh_dist = static_cast<float>(std::clamp(GetDoubleFlag("eot_shadow_distance_scale", 1.0), 0.4, 1.5));
    if (ImGui::SliderFloat("Shadow Distance", &sh_dist, 0.40f, 1.50f, "%.2fx")) {
      rex::cvar::SetFlagByName("eot_shadow_distance_scale", FmtFloat(sh_dist));
    }

    float cam_scale = static_cast<float>(std::clamp(GetDoubleFlag("eot_switch_camera_scale", 1.0), 0.5, 1.0));
    if (ImGui::SliderFloat("Secondary Camera Scale (PIP)", &cam_scale, 0.50f, 1.00f, "%.2fx")) {
      rex::cvar::SetFlagByName("eot_switch_camera_scale", FmtFloat(cam_scale));
    }

    ImGui::Spacing();
    ImGui::Separator();
    ImGui::Spacing();
    ImGui::TextColored(ImVec4(1.00f, 0.72f, 0.35f, 1.0f),
                       "RESTART-REQUIRED SETTINGS (Save to TOML -> Relaunch Game)");
    ImGui::Spacing();

    if (ImGui::Combo("Resolution", &pending_.res_idx, PendingRestartSettings::kResLabels, 6))
      pending_.dirty = true;
    if (ImGui::SliderFloat("Render Scale", &pending_.render_scale, 0.70f, 1.00f, "%.2f"))
      pending_.dirty = true;

    static constexpr const char* kShLabels[] = {"256 (Fastest)", "512 (Default)", "1024 (High)"};
    if (ImGui::Combo("Shadow Map Size", &pending_.shadow_size_idx, kShLabels, 3))
      pending_.dirty = true;

    static constexpr const char* kIoLabels[] = {"256 KB", "512 KB", "1024 KB (Recommended)"};
    if (ImGui::Combo("SD Card IO Read Window", &pending_.io_window_idx, kIoLabels, 3))
      pending_.dirty = true;

    if (ImGui::Checkbox("Maxwell Tiled Cache (GPU Binning)", &pending_.tiled_cache))
      pending_.dirty = true;
    ImGui::SameLine(380.0f);
    if (ImGui::Checkbox("Handheld 460.8 MHz GPU Clock", &pending_.handheld_460))
      pending_.dirty = true;

    if (ImGui::Checkbox("32-bit 10-bit RT (R10G10B10A2)", &pending_.rt10))
      pending_.dirty = true;
    ImGui::SameLine(380.0f);
    if (ImGui::Checkbox("Hardware sRGB8 Textures", &pending_.srgb8))
      pending_.dirty = true;

    if (ImGui::Checkbox("Uncompressed Swapchain", &pending_.uncomp_swap))
      pending_.dirty = true;
    ImGui::SameLine(380.0f);
    if (ImGui::Checkbox("Cached Command Lists", &pending_.cached_cmd))
      pending_.dirty = true;

    if (ImGui::Checkbox("XMA Wake Idle Worker Only (CPU Save)", &pending_.xma_wake_idle))
      pending_.dirty = true;

    if (ImGui::Checkbox("Lock-Free Handle Lookup (Striped)", &pending_.striped_handles))
      pending_.dirty = true;
    ImGui::SameLine(380.0f);
    if (ImGui::Checkbox("Direct Futex Critical Sections", &pending_.direct_futex))
      pending_.dirty = true;
  }

  void DrawDisplayTab() {
    ImGui::TextColored(ImVec4(0.45f, 0.92f, 0.55f, 1.0f), "DISPLAY & HUD (Live)");
    ImGui::Spacing();

    bool fps_on = GetBoolFlag("eot_switch_fps_counter", false);
    if (ImGui::Checkbox("Top-Left FPS Counter", &fps_on))
      rex::cvar::SetFlagByName("eot_switch_fps_counter", fps_on ? "true" : "false");

    bool pgamma = GetBoolFlag("eot_present_gamma", true);
    if (ImGui::Checkbox("Console Gamma LUT (Present)", &pgamma))
      rex::cvar::SetFlagByName("eot_present_gamma", pgamma ? "true" : "false");

    float bright = static_cast<float>(std::clamp(GetDoubleFlag("eot_brightness", 0.0), -0.35, 0.35));
    if (ImGui::SliderFloat("Brightness", &bright, -0.30f, 0.30f, "%+.2f"))
      rex::cvar::SetFlagByName("eot_brightness", FmtFloat(bright));

    float contrast = static_cast<float>(std::clamp(GetDoubleFlag("eot_contrast", 1.0), 0.6, 1.6));
    if (ImGui::SliderFloat("Contrast", &contrast, 0.70f, 1.50f, "%.2f"))
      rex::cvar::SetFlagByName("eot_contrast", FmtFloat(contrast));

    float sat = static_cast<float>(std::clamp(GetDoubleFlag("eot_saturation", 1.0), 0.4, 1.6));
    if (ImGui::SliderFloat("Saturation", &sat, 0.50f, 1.50f, "%.2f"))
      rex::cvar::SetFlagByName("eot_saturation", FmtFloat(sat));

    float gamma = static_cast<float>(std::clamp(GetDoubleFlag("eot_gamma", 1.0), 0.6, 1.6));
    if (ImGui::SliderFloat("Gamma", &gamma, 0.70f, 1.50f, "%.2f"))
      rex::cvar::SetFlagByName("eot_gamma", FmtFloat(gamma));

    static constexpr const char* kAspectVals[] = {"16:9", "16:10", "4:3", "auto"};
    const std::string cur_ar = GetStrFlag("eot_aspect_ratio", "16:9");
    int ar_idx = 0;
    for (int i = 0; i < 4; ++i) if (cur_ar == kAspectVals[i]) { ar_idx = i; break; }
    if (ImGui::Combo("Aspect Ratio", &ar_idx, kAspectVals, 4))
      rex::cvar::SetFlagByName("eot_aspect_ratio", kAspectVals[ar_idx]);

    ImGui::Spacing();
    if (ImGui::Button("Reset Color / Brightness", ImVec2(240.0f, 34.0f))) {
      rex::cvar::SetFlagByName("eot_brightness", "0.0");
      rex::cvar::SetFlagByName("eot_contrast", "1.0");
      rex::cvar::SetFlagByName("eot_saturation", "1.0");
      rex::cvar::SetFlagByName("eot_gamma", "1.0");
    }
  }

  void DrawSystemTab() {
    ImGui::TextColored(ImVec4(0.45f, 0.92f, 0.55f, 1.0f), "CONTROLS & AUDIO (Live)");
    ImGui::Spacing();

    bool xbox_pos = GetBoolFlag("input_xbox_layout", true);
    if (ImGui::Checkbox("Xbox Button Layout (Positional: B=A, A=B)", &xbox_pos))
      rex::cvar::SetFlagByName("input_xbox_layout", xbox_pos ? "true" : "false");

    int dz = std::clamp(GetIntFlag("input_stick_deadzone", 0), 0, 35);
    if (ImGui::SliderInt("Stick Deadzone (%)", &dz, 0, 35, "%d%%"))
      rex::cvar::SetFlagByName("input_stick_deadzone", std::to_string(dz));

    bool mute = GetBoolFlag("audio_mute", false);
    if (ImGui::Checkbox("Mute Audio", &mute))
      rex::cvar::SetFlagByName("audio_mute", mute ? "true" : "false");

    static constexpr const char* kComboLabels[] = {"L + R + Minus (Default)", "Minus Only (-)"};
    static constexpr const char* kComboVals[] = {"lr_minus", "minus"};
    int combo_idx = g_filter.combo.load(std::memory_order_relaxed) == static_cast<int>(PortMenuCombo::kMinus) ? 1 : 0;
    if (ImGui::Combo("Port Menu Shortcut", &combo_idx, kComboLabels, 2)) {
      rex::cvar::SetFlagByName("eot_port_menu_combo", kComboVals[combo_idx]);
      SyncComboFromCvar();
    }

    ImGui::Spacing();
    if (ImGui::Button("Send Back Button to Game (Upgrades / Objectives)", ImVec2(410.0f, 38.0f))) {
      g_filter.RequestSendBack(14);
      SyncGameInputBlock();
      return;
    }
    ImGui::TextDisabled("Tip: With L+R+Minus active, pressing Minus alone opens Upgrades normally.");

    ImGui::Spacing();
    ImGui::Separator();
    ImGui::Spacing();
    ImGui::TextColored(ImVec4(1.00f, 0.72f, 0.35f, 1.0f), "DIAGNOSTICS / PROFILING (Restart Required)");
    ImGui::Spacing();

    if (ImGui::Checkbox("CPU Stack Profiling (switch_profile_stacks)", &pending_.profile_stacks))
      pending_.dirty = true;
    if (ImGui::Checkbox("GPU Category Timing (eot_switch_gpu_categories)", &pending_.gpu_categories))
      pending_.dirty = true;
    if (ImGui::Checkbox("GPU Frame Capture (eot_record)", &pending_.record_gpu))
      pending_.dirty = true;
  }

  void DrawFooterBar() {
    if (ImGui::Button("Save to TOML", ImVec2(165.0f, 38.0f))) {
      SaveAllToToml();
    }
    ImGui::SameLine();
    const bool is_minus = g_filter.combo.load(std::memory_order_relaxed) == static_cast<int>(PortMenuCombo::kMinus);
    if (ImGui::Button(is_minus ? "Close (-)" : "Close (L+R+-)", ImVec2(150.0f, 38.0f))) {
      g_filter.RequestOpen(false);
      SyncGameInputBlock();
    }
    ImGui::SameLine();
    if (!status_msg_.empty()) {
      ImGui::TextColored(status_ok_ ? ImVec4(0.45f, 0.95f, 0.55f, 1.0f) : ImVec4(1.0f, 0.45f, 0.45f, 1.0f),
                         "  %s", status_msg_.c_str());
    } else if (pending_.dirty) {
      ImGui::TextColored(ImVec4(1.0f, 0.80f, 0.35f, 1.0f),
                         "  * Unsaved restart-required changes");
    }
  }

  void SaveAllToToml() {
    std::vector<TomlEntry> entries;
    auto add_b = [&](const char* k, bool v) { entries.push_back({k, v ? "true" : "false"}); };
    auto add_i = [&](const char* k, int v) { entries.push_back({k, std::to_string(v)}); };
    auto add_f = [&](const char* k, double v) { entries.push_back({k, FmtFloat(v, 2)}); };
    auto add_s = [&](const char* k, const std::string& v) { entries.push_back({k, QuoteToml(v)}); };

    // Live CVars
    add_i("eot_fps_limit", GetIntFlag("eot_fps_limit", 30));
    add_b("eot_vsync", GetBoolFlag("eot_vsync", true));
    add_b("eot_bloom", GetBoolFlag("eot_bloom", true));
    add_b("eot_depth_of_field", GetBoolFlag("eot_depth_of_field", true));
    add_b("eot_motion_blur", GetBoolFlag("eot_motion_blur", true));
    add_b("eot_color_grading", GetBoolFlag("eot_color_grading", true));
    add_b("eot_scene_copy_refresh", GetBoolFlag("eot_scene_copy_refresh", true));
    add_i("eot_anisotropy", GetIntFlag("eot_anisotropy", 4));
    add_i("eot_switch_anisotropy_cap", std::max(1, GetIntFlag("eot_anisotropy", 4)));
    add_i("eot_shadow_cascades", GetIntFlag("eot_shadow_cascades", 0));
    add_f("eot_shadow_distance_scale", GetDoubleFlag("eot_shadow_distance_scale", 1.0));
    add_f("eot_switch_camera_scale", GetDoubleFlag("eot_switch_camera_scale", 1.0));
    add_b("eot_deko_per_slot_spec", GetBoolFlag("eot_deko_per_slot_spec", true));
    add_b("eot_deko_async_spec", GetBoolFlag("eot_deko_async_spec", true));
    add_b("eot_switch_fps_counter", GetBoolFlag("eot_switch_fps_counter", false));
    add_b("eot_present_gamma", GetBoolFlag("eot_present_gamma", true));
    add_f("eot_brightness", GetDoubleFlag("eot_brightness", 0.0));
    add_f("eot_contrast", GetDoubleFlag("eot_contrast", 1.0));
    add_f("eot_saturation", GetDoubleFlag("eot_saturation", 1.0));
    add_f("eot_gamma", GetDoubleFlag("eot_gamma", 1.0));
    add_s("eot_aspect_ratio", GetStrFlag("eot_aspect_ratio", "16:9"));
    add_b("input_xbox_layout", GetBoolFlag("input_xbox_layout", true));
    add_i("input_stick_deadzone", GetIntFlag("input_stick_deadzone", 0));
    add_b("audio_mute", GetBoolFlag("audio_mute", false));
    add_s("eot_port_menu_combo", GetStrFlag("eot_port_menu_combo", "lr_minus"));

    // Restart-required staged settings
    add_s("eot_resolution", PendingRestartSettings::kResValues[pending_.res_idx]);
    add_f("eot_render_scale", pending_.render_scale);
    add_b("eot_deko_tiled_cache", pending_.tiled_cache);
    add_i("eot_shadow_map_size", PendingRestartSettings::kShadowSizes[pending_.shadow_size_idx]);
    add_b("eot_deko_10bit_rt", pending_.rt10);
    add_b("eot_deko_srgb8_tex", pending_.srgb8);
    add_b("eot_deko_uncompressed_swapchain", pending_.uncomp_swap);
    add_b("eot_deko_cached_commands", pending_.cached_cmd);
    add_b("eot_deko_handheld_460", pending_.handheld_460);
    add_b("audio_xma_kick_wake_idle_only", pending_.xma_wake_idle);
    add_b("kernel_handle_lookup_striped", pending_.striped_handles);
    add_b("kernel_critsec_direct_futex", pending_.direct_futex);
    add_i("masseffect_io_window_kb", PendingRestartSettings::kIoWindows[pending_.io_window_idx]);
    add_b("switch_profile_stacks", pending_.profile_stacks);
    add_b("eot_switch_gpu_categories", pending_.gpu_categories);
    add_b("eot_record", pending_.record_gpu);

    std::string err;
    if (SaveTomlFileAtomic(g_config_path, entries, err)) {
      status_ok_ = true;
      status_msg_ = pending_.dirty
                        ? "Saved! (Restart-required changes apply on next launch)"
                        : "Saved to " + g_config_path.filename().string();
      pending_.dirty = false;
      EOT_INFO("[port_menu] saved {} settings to {}", entries.size(), g_config_path.string());
    } else {
      status_ok_ = false;
      status_msg_ = "Save error: " + err;
      EOT_WARN("[port_menu] save failed: {}", err);
    }
  }

  PendingRestartSettings pending_;
  bool was_open_ = false;
  bool status_ok_ = true;
  std::string status_msg_;
};

std::unique_ptr<PortMenuDialog> g_dialog;

}  // namespace

void InitPortMenu(rex::ui::ImGuiDrawer* drawer, std::filesystem::path config_path) {
  g_config_path = std::move(config_path);
  SyncComboFromCvar();
  if (drawer && !g_dialog) {
    g_dialog = std::make_unique<PortMenuDialog>(drawer);
    EOT_INFO("[port_menu] ready: combo={} config={}",
             GetStrFlag("eot_port_menu_combo", "lr_minus"), g_config_path.string());
  }
}

void ShutdownPortMenu() {
  g_filter.RequestOpen(false);
  SyncGameInputBlock();
  g_dialog.reset();
}

bool PortMenuWantsDraw() {
  SyncGameInputBlock();
  return g_filter.open.load(std::memory_order_acquire);
}

}  // namespace eot::nx::deko

extern "C" uint64_t EotPortMenuFilterButtons(uint64_t held, uint16_t* inject_xinput) {
  const uint64_t out = eot::nx::deko::g_filter.FilterButtons(held, inject_xinput);
  eot::nx::deko::SyncGameInputBlock();
  return out;
}
