# Checked Horizon device adapter; the upstream checkout is left intact.
set(_eot_device "${_eot_native_src}/gpu/device.cpp")
file(READ "${_eot_device}" _eot_device_text)
string(REPLACE "\r\n" "\n" _eot_device_text "${_eot_device_text}")
string(SHA256 _eot_device_hash "${_eot_device_text}")
if(NOT _eot_device_hash STREQUAL "e09e474cf439d4bbffd06e9d8a72c60959176467c3f220f27248256775f5db68")
    message(FATAL_ERROR "Review changed native device code before applying its Horizon adapter")
endif()
set(_device_edits_old "")
set(_device_old [=[
#include <SDL3/SDL.h>
]=])
set(_device_new [=[
#include <switch.h>
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
#if !defined(_WIN32)
#include <dlfcn.h>
]=])
set(_device_new [=[
#if !defined(_WIN32) && !defined(__SWITCH__)
#include <dlfcn.h>
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
std::string PanelMode() {
  int count = 0;
  SDL_Window **windows = SDL_GetWindows(&count);
  SDL_Window *win = (windows && count > 0) ? windows[0] : nullptr;
  SDL_free(windows);
  if (!win)
    return "unknown";
  const SDL_DisplayMode *mode = SDL_GetCurrentDisplayMode(SDL_GetDisplayForWindow(win));
  if (!mode)
    return "unknown";
  return fmt::format("{}x{} @ {:.0f} Hz", mode->w, mode->h, mode->refresh_rate);
}
]=])
set(_device_new [=[
std::string PanelMode() { return "1280x720 @ 60 Hz (handheld)"; }
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
#elif defined(PLUME_SDL_VULKAN_ENABLED)
]=])
set(_device_new [=[
#elif defined(__SWITCH__)
  render_window = nwindowGetDefault();
#elif defined(PLUME_SDL_VULKAN_ENABLED)
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
#if defined(_WIN32) || defined(__linux__)
    n =
]=])
set(_device_new [=[
#if defined(__SWITCH__)
    n = 3;
#elif defined(_WIN32) || defined(__linux__)
    n =
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
void RenderDocInit() {
  if (g_rdoc || Settings::RenderDocFrame() <= 0)
    return;
  const std::string dll = Settings::RenderDocDll();
#if defined(_WIN32)
  HMODULE mod = LoadLibraryA(dll.c_str());
  if (!mod) {
    EOT_ERROR("[rdc] LoadLibrary({}) failed ({})", dll, GetLastError());
    return;
  }
  auto get_api = reinterpret_cast<pRENDERDOC_GetAPI>(GetProcAddress(mod, "RENDERDOC_GetAPI"));
#else
  const std::string so = dll.ends_with(".dll") ? "librenderdoc.so" : dll;
  void *mod = ::dlopen(so.c_str(), RTLD_NOW | RTLD_NOLOAD);
  if (!mod)
    mod = ::dlopen(so.c_str(), RTLD_NOW);
  if (!mod) {
    EOT_ERROR("[rdc] dlopen({}) failed ({})", so, ::dlerror());
    return;
  }
  auto get_api = reinterpret_cast<pRENDERDOC_GetAPI>(::dlsym(mod, "RENDERDOC_GetAPI"));
#endif
  if (!get_api || !get_api(eRENDERDOC_API_Version_1_6_0, reinterpret_cast<void **>(&g_rdoc)) ||
      !g_rdoc) {
    EOT_ERROR("[rdc] RENDERDOC_GetAPI failed");
    g_rdoc = nullptr;
    return;
  }
  const std::string path = Settings::RenderDocPath();
  g_rdoc->SetCaptureFilePathTemplate(path.c_str());
  g_rdoc->SetCaptureOptionU32(eRENDERDOC_Option_CaptureCallstacks, 0);
  g_rdoc->SetCaptureOptionU32(eRENDERDOC_Option_RefAllResources, 1);
  int major = 0, minor = 0, patch = 0;
  g_rdoc->GetAPIVersion(&major, &minor, &patch);
  EOT_INFO("[rdc] RenderDoc {}.{}.{} loaded from {}; capturing guest frame {} to {}", major,
           minor, patch, dll, Settings::RenderDocFrame(), path);
}
]=])
set(_device_new [=[
void RenderDocInit() {}
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
#include <renderdoc_app.h>
]=])
set(_device_new [=[
// RenderDoc is a desktop capture integration.
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
namespace {
RENDERDOC_API_1_6_0 *g_rdoc = nullptr;
bool g_rdoc_capturing = false;
}
]=])
set(_device_new [=[

]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_device_old [=[
void RenderDocFrameBoundary(u64 guest_frame_just_presented) {
  if (!g_rdoc)
    return;
  const u64 target = static_cast<u64>(Settings::RenderDocFrame());
  if (!g_rdoc_capturing && guest_frame_just_presented + 1 == target) {
    g_rdoc->StartFrameCapture(nullptr, nullptr);
    g_rdoc_capturing = true;
    EOT_INFO("[rdc] StartFrameCapture before guest frame {}", target);
  } else if (g_rdoc_capturing && guest_frame_just_presented == target) {
    const u32 ok = g_rdoc->EndFrameCapture(nullptr, nullptr);
    g_rdoc_capturing = false;
    u32 count = g_rdoc->GetNumCaptures();
    char name[512] = {};
    u32 len = sizeof(name);
    if (count)
      g_rdoc->GetCapture(count - 1, name, &len, nullptr);
    EOT_INFO("[rdc] EndFrameCapture after guest frame {} -> ok={} captures={} last={}", target,
             ok, count, name);
  }
}
]=])
set(_device_new [=[
void RenderDocFrameBoundary(u64) {}
]=])
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
# Match the physical counter with its reported frequency; no busy calibration.
set(_device_old [=[
  static const f64 ms_per_tick = [] {
    const auto s0 = std::chrono::steady_clock::now();
    const u64 t0 = PerfNow();
    auto s1 = s0;
    do {
      s1 = std::chrono::steady_clock::now();
    } while (std::chrono::duration<f64, std::milli>(s1 - s0).count() < 2.0);
    const u64 t1 = PerfNow();
    return std::chrono::duration<f64, std::milli>(s1 - s0).count() /
           static_cast<f64>(std::max<u64>(1, t1 - t0));
  }();
]=])
set(_device_new [=[
  static const f64 ms_per_tick = [] {
#if defined(__SWITCH__)
    const u64 frequency = armGetSystemTickFreq();
    EOT_INFO("[gpu] Horizon CPU counter: CNTPCT_EL0, {} Hz", frequency);
    return 1000.0 / static_cast<f64>(frequency);
#else
    const auto s0 = std::chrono::steady_clock::now();
    const u64 t0 = PerfNow();
    auto s1 = s0;
    do {
      s1 = std::chrono::steady_clock::now();
    } while (std::chrono::duration<f64, std::milli>(s1 - s0).count() < 2.0);
    const u64 t1 = PerfNow();
    return std::chrono::duration<f64, std::milli>(s1 - s0).count() /
           static_cast<f64>(std::max<u64>(1, t1 - t0));
#endif
  }();
]=])
string(FIND "${_eot_device_text}" "${_device_old}" _counter_match)
if(_counter_match LESS 0)
    message(FATAL_ERROR "Reviewed native CPU frequency edit no longer matches")
endif()
string(REPLACE "${_device_old}" "${_device_new}" _eot_device_text "${_eot_device_text}")
set(_eot_device_adapted "${CMAKE_CURRENT_BINARY_DIR}/native-switch/device.cpp")
set(_copy_changed TRUE)
if(EXISTS "${_eot_device_adapted}")
    file(READ "${_eot_device_adapted}" _copy_before)
    if(_copy_before STREQUAL _eot_device_text)
        set(_copy_changed FALSE)
    endif()
endif()
if(_copy_changed)
    file(WRITE "${_eot_device_adapted}" "${_eot_device_text}")
endif()
list(REMOVE_ITEM _eot_native_sources "${_eot_device}")
list(APPEND _eot_native_sources "${_eot_device_adapted}")
