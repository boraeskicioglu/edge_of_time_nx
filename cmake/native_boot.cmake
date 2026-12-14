if(NOT REXGLUE_PLATFORM_SWITCH OR NOT TARGET eot_native_cache)
    message(FATAL_ERROR "Native boot requires the reviewed Switch renderer and full shader cache")
endif()
set(_headless_aliases "${CMAKE_CURRENT_BINARY_DIR}/native-switch/headless_ring_aliases.h")
add_custom_target(eot_native_headless_audit
    COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/check_native_hooks.py"
        --headless --aliases "${_headless_aliases}"
    WORKING_DIRECTORY "${EOT_ROOT}" VERBATIM)
add_executable(eot_native_boot "${EOT_ROOT}/native/main.cpp"
    "${EOT_ROOT}/native/vanilla_handheld.cpp"
    "${EOT_ROOT}/native/shader_uniforms.cpp"
    "${EOT_ROOT}/native/renderer_options.cpp"
    "${EOT_ROOT}/native/gpu_workload.cpp"
    "${EOT_ROOT}/native/fps_overlay.cpp"
    "${EOT_ROOT}/native/swap_shadow.cpp"
    "${EOT_ROOT}/native/pipeline_cache.cpp"
    "${EOT_ROOT}/native/graphics_libraries.cpp"
    "${EOT_ROOT}/native/boot_progress.cpp"
    "${EOT_ROOT}/native/headless_ring.cpp"
    "${EOT_ROOT}/native/disabled_gpu_plugin.cpp"
    "${_eot_native_src}/gpu/imgui_overlay.cpp")
add_dependencies(eot_native_boot eot_native_headless_audit)
set_source_files_properties("${EOT_ROOT}/native/headless_ring.cpp" PROPERTIES
    COMPILE_OPTIONS "-include;${_headless_aliases}")
target_link_libraries(eot_native_boot PRIVATE eot_boot_recomp eot_native_core eot_native_cache rex::runtime plume)
target_include_directories(eot_native_boot BEFORE PRIVATE "${EOT_GENERATED}/default"
    "${CMAKE_CURRENT_BINARY_DIR}/native-switch" "${_eot_native_src}" "${EOT_ROOT}/native")
target_compile_definitions(eot_native_boot PRIVATE EOT_NX_RENDER_SNAPSHOT_ABI=1 EOT_NX_GPU_BUDGET_ABI=1)
target_compile_options(eot_native_boot PRIVATE -ffp-contract=off -fno-strict-aliasing -g1 -fno-omit-frame-pointer)
# Empty plugin list is intentional: this app renders through Plume, and its
# headless guest-ring overrides must never coexist with a PM4/Xenos consumer.
rexglue_configure_target(eot_native_boot)
eot_link_guest_module(eot_native_boot eot_disc_audit_GameLogic)
rexglue_switch_add_nro(eot_native_boot NAME "Edge of Time NX - Native Boot"
    AUTHOR "EOT NX contributors" VERSION "0.4.20")
target_link_options(eot_native_boot PRIVATE "-Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/eot_native_boot.map")

configure_file("${EOT_ROOT}/native/eot_native_boot.toml" "${CMAKE_CURRENT_BINARY_DIR}/eot_native_boot.toml" COPYONLY)
