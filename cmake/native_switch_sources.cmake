# The desktop window diagnostics use SDL; Horizon reports focus through libnx.
set(_eot_present "${_eot_native_src}/gpu/present.cpp")
file(READ "${_eot_present}" _eot_present_text)
string(REPLACE "\r\n" "\n" _eot_present_text "${_eot_present_text}")
string(SHA256 _eot_present_hash "${_eot_present_text}")
if(NOT _eot_present_hash STREQUAL "1917e35dff51c3d645bdc33d2940f6dab4ace6d17c6a09f626efa6fb3d260df8")
    message(FATAL_ERROR "Review the changed native present code before applying its Horizon adapter")
endif()
string(REPLACE "#include <SDL3/SDL.h>" "#include <switch.h>" _eot_present_text "${_eot_present_text}")
set(_desktop_focus [=[
  static SDL_WindowFlags last_window = ~SDL_WindowFlags{0};
  int window_count = 0;
  if (SDL_Window **windows = SDL_GetWindows(&window_count)) {
    constexpr SDL_WindowFlags kWatched = SDL_WINDOW_INPUT_FOCUS | SDL_WINDOW_OCCLUDED | SDL_WINDOW_MINIMIZED;
    const SDL_WindowFlags now = window_count > 0 ? SDL_GetWindowFlags(windows[0]) & kWatched : 0;
    SDL_free(windows);
    if (now != last_window) {
      EOT_INFO("[window] {}{}{}", (now & SDL_WINDOW_INPUT_FOCUS) ? "focused" : "not focused",
               (now & SDL_WINDOW_OCCLUDED) ? ", occluded" : "", (now & SDL_WINDOW_MINIMIZED) ? ", minimized" : "");
      last_window = now;
    }
  }
]=])
set(_horizon_focus [=[
  static int last_focus = -1;
  const int focus = static_cast<int>(appletGetFocusState());
  if (focus != last_focus) {
    EOT_INFO("[window] {}", focus == AppletFocusState_InFocus ? "focused" : "not focused");
    last_focus = focus;
  }
]=])
string(FIND "${_eot_present_text}" "${_desktop_focus}" _focus_position)
if(_focus_position LESS 0)
    message(FATAL_ERROR "Native desktop focus report no longer matches")
endif()
string(REPLACE "${_desktop_focus}" "${_horizon_focus}" _eot_present_text "${_eot_present_text}")
# Keep a compact, bounded summary visible at the native boot's info log level.
# The upstream detailed per-frame DEBUG diagnostics retain their existing level.
set(_perf_anchor [=[  EOT_DEBUG("[perf] ]=])
set(_perf_info [=[  EOT_INFO("[native_perf] {} frames through guest {}; wall {:.2f} ms/f; cpu capture {:.2f} wait {:.2f} draw {:.2f} resolve {:.2f} upload {:.2f} submit {:.2f} fence {:.2f}; gpu {}",
           p.frames, s.guest_frames, p.frame_ms / n, p.capture_ms / n, p.present_wait_ms / n,
           p.draw_ms / n, p.resolve_ms / n, p.upload_ms / n, p.submit_ms / n, p.fence_ms / n,
           GpuTimingSummary(p));
  EOT_DEBUG("[perf] ]=])
string(FIND "${_eot_present_text}" "${_perf_anchor}" _perf_position)
if(_perf_position LESS 0)
    message(FATAL_ERROR "Native periodic perf report no longer matches")
endif()
string(REPLACE "${_perf_anchor}" "${_perf_info}" _eot_present_text "${_eot_present_text}")
set(_eot_present_adapted "${CMAKE_CURRENT_BINARY_DIR}/native-switch/present.cpp")
file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/native-switch")
set(_copy_changed TRUE)
if(EXISTS "${_eot_present_adapted}")
    file(READ "${_eot_present_adapted}" _copy_before)
    if(_copy_before STREQUAL _eot_present_text)
        set(_copy_changed FALSE)
    endif()
endif()
if(_copy_changed)
    file(WRITE "${_eot_present_adapted}" "${_eot_present_text}")
endif()
list(REMOVE_ITEM _eot_native_sources "${_eot_present}")
list(APPEND _eot_native_sources "${_eot_present_adapted}")
