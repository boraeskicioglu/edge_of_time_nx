# Keep the pinned SDK untouched; compile a checked copy for bounded diagnostics.
function(eot_configure_switch_profiler)
    set(original "${EOT_ROOT}/sources/sa2-nx/sdk/src/ui/switch_perf.cpp")
    file(READ "${original}" profiler)
    string(REPLACE "\r\n" "\n" profiler "${profiler}")
    string(SHA256 profiler_sha "${profiler}")
    if(NOT profiler_sha STREQUAL "a9b14327c86620db81c0aed123c614550a25a99b90657188f6a3419de08faf6a")
        message(FATAL_ERROR "Switch profiler source changed; review the EOT diagnostic adaptation first")
    endif()
    string(REPLACE "kSampleIntervalNs = 1000000ULL;  // 1 ms"
                   "kSampleIntervalNs = 10000000ULL;  // EOT diagnostic: 10 ms" profiler "${profiler}")
    string(REPLACE "active (1 ms)" "active (10 ms, at most 30 s)" profiler "${profiler}")
    # A registered false must disable sampling even with a stale flag file.
    string(REPLACE "} else if (set_explicitly) {"
        "} else if (v == \"false\" || v == \"0\" || set_explicitly) {" profiler "${profiler}")
    string(REPLACE "#include <switch.h>"
        "#include <switch.h>\n#include \"${EOT_ROOT}/native/profile_window.h\"\nextern \"C\" bool EotSwitchPerfSceneReady() __attribute__((weak));"
        profiler "${profiler}")
    set(before [=[  size_t rr = 0;
  size_t mode_index = 0;
  while (true) {
    __real_svcSleepThread(sample_stacks ? kSampleIntervalNs : kPassiveIntervalNs);]=])
    set(after [=[  size_t rr = 0;
  size_t mode_index = 0;
  const bool sampling_requested = sample_stacks;
  sample_stacks = false;
  eot::nx::ProfileWindow sample_window;
  while (true) {
    const bool was_sampling = sample_stacks;
    const bool scene_ready = !EotSwitchPerfSceneReady || EotSwitchPerfSceneReady();
    sample_stacks = sample_window.Update(sampling_requested, scene_ready, armGetSystemTick(), tick_freq);
    if (sample_stacks && !was_sampling) {
      if (FILE* f = std::fopen(ReportPath().c_str(), "a")) {
        std::fputs("EOT stack sampling started in main scene (10 ms, 30 s window)\n", f);
        std::fclose(f);
      }
    }
    if (was_sampling && !sample_stacks) {
      if (FILE* f = std::fopen(ReportPath().c_str(), "a")) {
        std::fputs("EOT stack sampling stopped after 30 s; passive counters continue\n", f);
        std::fclose(f);
      }
    }
    __real_svcSleepThread(sample_stacks ? kSampleIntervalNs : kPassiveIntervalNs);]=])
    string(REPLACE "\r\n" "\n" profiler "${profiler}")
    string(FIND "${profiler}" "${before}" location)
    if(location EQUAL -1)
        message(FATAL_ERROR "Switch profiler loop did not match the reviewed source")
    endif()
    string(REPLACE "${before}" "${after}" profiler "${profiler}")
    set(generated "${CMAKE_CURRENT_BINARY_DIR}/eot-switch-diagnostics/switch_perf.cpp")
    file(CONFIGURE OUTPUT "${generated}" CONTENT "${profiler}" @ONLY)
    get_target_property(startup_sources rexglue_switch_startup SOURCES)
    set(found 0)
    set(adapted_sources "")
    foreach(source IN LISTS startup_sources)
        if(source MATCHES "(^|/)switch_perf\\.cpp$")
            list(APPEND adapted_sources "${generated}")
            math(EXPR found "${found} + 1")
        else()
            list(APPEND adapted_sources "${source}")
        endif()
    endforeach()
    if(NOT found EQUAL 1)
        message(FATAL_ERROR "Expected one profiler source in rexglue_switch_startup")
    endif()
    set_property(TARGET rexglue_switch_startup PROPERTY SOURCES "${adapted_sources}")
endfunction()
