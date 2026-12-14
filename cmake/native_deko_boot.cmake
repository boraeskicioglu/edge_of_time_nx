# Separate native game target. Existing Vulkan source/object/NRO targets retain
# their original sources and include paths.
if(NOT TARGET eot_native_core)
    message(FATAL_ERROR "deko game requires the reviewed native frontend adapters")
endif()
set(_deko_generated "${CMAKE_CURRENT_BINARY_DIR}/native-deko")
file(MAKE_DIRECTORY "${_deko_generated}")
file(WRITE "${_deko_generated}/inputs.txt" "")
foreach(_source IN LISTS _eot_native_sources)
    file(APPEND "${_deko_generated}/inputs.txt" "${_source}\n")
endforeach()
set(_deko_version "0.5.0-dev7")
if(EOT_ULTIMATE_BASE)
    set(_deko_version "1.0.0")
endif()
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_deko_game_renderer.py"
    --sources "${_deko_generated}/inputs.txt" --output "${_deko_generated}" --version "${_deko_version}" COMMAND_ERROR_IS_FATAL ANY)
include("${_deko_generated}/sources.cmake")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_deko_game_renderer.py" "${EOT_ROOT}/out/deko-host-shaders/blit_ps.glsl"
    "${EOT_ROOT}/native/deko3d/shaders/resolve_copy.frag"
    "${EOT_ROOT}/native/deko3d/icon.jpg"
    "${EOT_ROOT}/out/deko-tools-p757/uam/uam.exe"
    "${EOT_ROOT}/out/deko-spec-v4-p757/report.json")
set(Python3_EXECUTABLE "${EOT_NATIVE_PYTHON}")
add_subdirectory("${EOT_ROOT}/native/deko3d/game_backend" deko-game-plume)
set(_deko_plume "${EOT_ROOT}/sources/research/sa2-deko/app/thirdparty/plume")
if(EOT_ULTIMATE_BASE)
    set(_deko_plume "${EOT_ULTIMATE_BASE}/app/thirdparty/plume")
endif()
# Replace this one object only in the deko executable. Original codegen and the
# Vulkan/bootstrap object libraries remain untouched.
set(_deko_gc "${CMAKE_CURRENT_BINARY_DIR}/deko-guest-gc")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_deko_guest_gc.py"
    --output "${_deko_gc}" COMMAND_ERROR_IS_FATAL ANY)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EOT_ROOT}/tools/prepare_deko_guest_gc.py")
if(NOT EOT_ULTIMATE_BASE)
    set(_deko_audio "${CMAKE_CURRENT_BINARY_DIR}/deko-xma")
    execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_deko_xma.py"
        "${_deko_audio}" COMMAND_ERROR_IS_FATAL ANY)
    set(_deko_audio_units "${_deko_audio}/xma_decoder.cpp" "${_deko_audio}/xma_context.cpp"
        "${_deko_audio}/xboxkrnl_audio_xma.cpp")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EOT_ROOT}/tools/prepare_deko_xma.py")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EOT_ROOT}/out/deko-texture-overlay-v3/report.json")
add_library(eot_deko_gc_patch OBJECT "${_deko_gc}/eot_disc_audit_recomp.25.cpp")
set(_deko_dsp "${CMAKE_CURRENT_BINARY_DIR}/deko-guest-dsp")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_deko_guest_dsp.py"
    "${_deko_dsp}" COMMAND_ERROR_IS_FATAL ANY)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EOT_ROOT}/tools/prepare_deko_guest_dsp.py")
target_sources(eot_deko_gc_patch PRIVATE "${_deko_dsp}/eot_disc_audit_recomp.52.cpp" "${_deko_dsp}/eot_disc_audit_recomp.42.cpp")
target_link_libraries(eot_deko_gc_patch PRIVATE rex::runtime)
target_include_directories(eot_deko_gc_patch PRIVATE "${EOT_GENERATED}/default" "${EOT_ROOT}/native/deko3d")
target_precompile_headers(eot_deko_gc_patch PRIVATE "${EOT_GENERATED}/default/eot_disc_audit_pch.h")
target_compile_options(eot_deko_gc_patch PRIVATE -ffp-contract=off -fno-strict-aliasing -g1 -fno-omit-frame-pointer
    "-include" "${EOT_ROOT}/tools/gcc_guest_alias.h")
rexglue_apply_target_settings(eot_deko_gc_patch)
add_library(eot_native_deko_core OBJECT ${EOT_DEKO_RENDERER_SOURCES}
    "${EOT_ROOT}/native/display_switch.cpp" "${EOT_ROOT}/native/zcull_policy.cpp")
target_include_directories(eot_native_deko_core BEFORE PRIVATE "${_deko_generated}" "${CMAKE_CURRENT_BINARY_DIR}/deko-game-plume/generated"
    "${_deko_plume}" "${EOT_ROOT}/native/deko3d"
    "${CMAKE_CURRENT_BINARY_DIR}/native-switch" "${_eot_native_src}" "${EOT_ROOT}/native"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/renderdoc"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/xxHash"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/smol-v/source"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/stb"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/zstd/lib")
target_link_libraries(eot_native_deko_core PRIVATE rex::runtime eot_plume_deko_game)
target_compile_definitions(eot_native_deko_core PRIVATE EOT_NX_RENDER_SNAPSHOT_ABI=1 EOT_NX_GPU_BUDGET_ABI=1 EOT_DEKO3D=1)
target_compile_options(eot_native_deko_core PRIVATE -ffp-contract=off -fno-strict-aliasing)
rexglue_apply_target_settings(eot_native_deko_core)
add_dependencies(eot_native_deko_core eot_native_hook_audit)
foreach(_hook IN ITEMS state resource)
    set_source_files_properties("${_deko_generated}/${_hook}.cpp" PROPERTIES COMPILE_OPTIONS "-include;${_native_aliases}")
endforeach()
add_executable(eot_native_deko "${_deko_generated}/main.cpp" "${EOT_ROOT}/native/deko3d/game_uniforms.cpp"
    ${_deko_audio_units}
    "${EOT_ROOT}/native/deko3d/guest_gc_compat.cpp"
    "${EOT_ROOT}/native/deko3d/handheld_clock.cpp"
    "${EOT_ROOT}/native/deko3d/game_support.cpp" "${EOT_ROOT}/native/deko3d/shader_archive.cpp"
    "${EOT_ROOT}/native/deko3d/zstd_dksh_cache.cpp"
    "${EOT_ROOT}/native/deko3d/post_effects_nx.cpp")
if(EOT_ULTIMATE_BASE)
    target_sources(eot_native_deko PRIVATE "${EOT_ROOT}/native/deko3d/port_menu.cpp")
endif()
target_sources(eot_native_deko PRIVATE
    "${EOT_ROOT}/native/vanilla_handheld.cpp" "${_deko_generated}/renderer_options.cpp"
    "${EOT_ROOT}/native/gpu_workload.cpp" "${EOT_ROOT}/native/fps_overlay.cpp" "${EOT_ROOT}/native/swap_shadow.cpp"
    "${EOT_ROOT}/native/boot_progress.cpp" "${EOT_ROOT}/native/headless_ring.cpp" "${EOT_ROOT}/native/disabled_gpu_plugin.cpp"
    "${_eot_native_src}/gpu/imgui_overlay.cpp" "${EOT_ROOT}/out/native/shader_cache_switch.cpp")
target_include_directories(eot_native_deko BEFORE PRIVATE "${_deko_generated}" "${CMAKE_CURRENT_BINARY_DIR}/deko-game-plume/generated"
    "${EOT_SWITCH_SDK}/thirdparty/FFmpeg"
    "${_deko_plume}" "${EOT_ROOT}/native/deko3d" "${EOT_GENERATED}/default"
    "${CMAKE_CURRENT_BINARY_DIR}/native-switch" "${_eot_native_src}" "${EOT_ROOT}/native"
    "${_eot_native_src}/gpu/shaders")
target_compile_definitions(eot_native_deko PRIVATE EOT_DEKO3D=1 EOT_NX_RENDER_SNAPSHOT_ABI=1 EOT_NX_GPU_BUDGET_ABI=1)
target_compile_options(eot_native_deko PRIVATE -ffp-contract=off -fno-strict-aliasing -g1 -fno-omit-frame-pointer)
target_sources(eot_native_deko PRIVATE
    "$<FILTER:$<TARGET_OBJECTS:eot_boot_recomp>,EXCLUDE,eot_disc_audit_recomp[.](25|42|52)[.]cpp[.]obj$>"
    $<TARGET_OBJECTS:eot_deko_gc_patch>)
target_link_libraries(eot_native_deko PRIVATE eot_native_deko_core rex::runtime eot_plume_deko_game z zstd)
add_dependencies(eot_native_deko eot_boot_recomp)
add_dependencies(eot_native_deko eot_native_headless_audit)
set_source_files_properties("${EOT_ROOT}/out/native/shader_cache_switch.cpp" PROPERTIES COMPILE_OPTIONS "-O0;-w")
rexglue_configure_target(eot_native_deko)
if(NOT EOT_ULTIMATE_BASE)
# The SDK whole-links the runtime before the application objects. Remove the
# three replaced members from a private copy so their constructors also run once.
set(_deko_runtime "${CMAKE_CURRENT_BINARY_DIR}/deko-runtime-core.a")
add_custom_command(OUTPUT "${_deko_runtime}"
    COMMAND "${CMAKE_COMMAND}" -E copy "$<TARGET_FILE:rexruntime>" "${_deko_runtime}.tmp"
    COMMAND "${CMAKE_AR}" d "${_deko_runtime}.tmp" xma_decoder.cpp.obj xma_context.cpp.obj xboxkrnl_audio_xma.cpp.obj
    COMMAND "${CMAKE_COMMAND}" -E rename "${_deko_runtime}.tmp" "${_deko_runtime}"
    DEPENDS rexruntime VERBATIM)
add_custom_target(eot_deko_runtime_core DEPENDS "${_deko_runtime}")
add_dependencies(eot_native_deko eot_deko_runtime_core)
get_target_property(_deko_options eot_native_deko LINK_OPTIONS)
set(_sdk_whole "LINKER:--whole-archive,$<TARGET_FILE:rexruntime>,--no-whole-archive")
if(NOT _sdk_whole IN_LIST _deko_options)
    message(FATAL_ERROR "Recheck deko XMA member replacement against the SDK runtime link options")
endif()
list(REMOVE_ITEM _deko_options "${_sdk_whole}")
set_property(TARGET eot_native_deko PROPERTY LINK_OPTIONS ${_deko_options}
    "LINKER:--whole-archive,${_deko_runtime},--no-whole-archive")
set_property(TARGET eot_native_deko APPEND PROPERTY LINK_DEPENDS "${_deko_runtime}")
endif()
eot_link_guest_module(eot_native_deko eot_disc_audit_GameLogic)
rexglue_switch_add_nro(eot_native_deko NAME "Spider-Man: Edge of Time NX" AUTHOR "EOT NX contributors" VERSION "${_deko_version}" ICON "${EOT_ROOT}/native/deko3d/icon.jpg")
target_link_options(eot_native_deko PRIVATE "-Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/eot_native_deko.map")
