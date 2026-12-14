# Compile the pinned native EOT renderer core for AArch64 without activating it.
if(NOT REXGLUE_PLATFORM_SWITCH)
    message(FATAL_ERROR "The native renderer compile check targets libnx")
endif()
set(_eot_native_src "${EOT_ROOT}/sources/EdgeOfTimeRecomp/src")
set(PLUME_SWITCH_ENABLED ON CACHE BOOL "" FORCE)
set(PLUME_SWITCH_VOLK_DIR "${EOT_ROOT}/sources/volk-switch" CACHE PATH "" FORCE)
set(PLUME_SDL_VULKAN_ENABLED OFF CACHE BOOL "" FORCE)
add_subdirectory("${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/plume" native-plume EXCLUDE_FROM_ALL)
include("${EOT_ROOT}/cmake/native_switch_vma.cmake")
set(_eot_native_units
    gpu/hooks/state.cpp gpu/hooks/resource.cpp gpu/device.cpp gpu/taa.cpp gpu/format.cpp gpu/vertex_layout.cpp gpu/textures.cpp gpu/surfaces.cpp
    gpu/draw.cpp gpu/resolve.cpp gpu/frame_ring.cpp gpu/render_thread.cpp
    gpu/present.cpp gpu/settings.cpp gpu/trace.cpp gpu/gpu_timing.cpp
    gpu/memory_report.cpp gpu/pipeline/pipeline_cache.cpp
    gpu/pipeline/pso_records.cpp gpu/pipeline/pso_precache.cpp
    gpu/pipeline/pso_predictor.cpp gpu/shaders/guest_shaders.cpp)
set(_eot_native_sources "")
foreach(unit IN LISTS _eot_native_units)
    list(APPEND _eot_native_sources "${_eot_native_src}/${unit}")
endforeach()
include("${EOT_ROOT}/cmake/native_switch_sources.cmake")
include("${EOT_ROOT}/cmake/native_switch_device.cmake")
include("${EOT_ROOT}/cmake/native_switch_thread.cmake")
include("${EOT_ROOT}/cmake/native_switch_cpu.cmake")
include("${EOT_ROOT}/cmake/native_switch_zcull.cmake")
include("${EOT_ROOT}/cmake/native_switch_memory.cmake")
include("${EOT_ROOT}/cmake/native_switch_performance.cmake")
include("${EOT_ROOT}/cmake/native_switch_uniforms.cmake")
include("${EOT_ROOT}/cmake/native_switch_renderer_optimization.cmake")
include("${EOT_ROOT}/cmake/native_switch_pixel.cmake")
include("${EOT_ROOT}/cmake/native_switch_stutter.cmake")
include("${EOT_ROOT}/cmake/native_switch_swap.cmake")
include("${EOT_ROOT}/cmake/native_switch_gpu_budget.cmake")
include("${EOT_ROOT}/cmake/native_switch_camera.cmake")
include("${EOT_ROOT}/cmake/native_switch_postprocess.cmake")
add_library(eot_native_core OBJECT ${_eot_native_sources} "${EOT_ROOT}/native/display_switch.cpp" "${EOT_ROOT}/native/zcull_policy.cpp"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/smol-v/source/smolv.cpp")
target_link_libraries(eot_native_core PRIVATE rex::runtime plume)
target_include_directories(eot_native_core BEFORE PRIVATE
    "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    "${_eot_native_src}"
    "${EOT_ROOT}/native"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/renderdoc"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/xxHash"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/smol-v/source"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/stb"
    "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/zstd/lib"
    "${EOT_ROOT}/out/mesa/sdk/include")
# Force all consumers to rebuild when the capture packet layout changes.
# A newly shadowed header is not an old Ninja dependency. Bump the compile
# contract so every existing object discovers the checked settings override.
target_compile_definitions(eot_native_core PRIVATE EOT_NX_RENDER_SNAPSHOT_ABI=1 EOT_NX_GPU_BUDGET_ABI=1)
target_compile_options(eot_native_core PRIVATE -ffp-contract=off -fno-strict-aliasing)
rexglue_apply_target_settings(eot_native_core)
# Deliberately no target_link_libraries(eot_boot ...): device, hooks and
# real rendering must be validated before replacing the current GPU plugin.

include("${EOT_ROOT}/cmake/native_host_shaders.cmake")

set(_native_aliases "${CMAKE_CURRENT_BINARY_DIR}/native-switch/disc_hook_aliases.h")
if(NOT EOT_NATIVE_PYTHON)
    message(FATAL_ERROR "Use tools/build_native_check.ps1 to audit the native hooks")
endif()
add_custom_target(eot_native_hook_audit
    COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/check_native_hooks.py"
        --aliases "${_native_aliases}"
    WORKING_DIRECTORY "${EOT_ROOT}" VERBATIM)
add_dependencies(eot_native_core eot_native_hook_audit)
set_source_files_properties("${_eot_native_src}/gpu/hooks/state.cpp"
    "${_eot_native_src}/gpu/hooks/resource.cpp" PROPERTIES
    COMPILE_OPTIONS "-include;${_native_aliases}")

file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/native-switch/core-objects.txt"
    CONTENT "$<JOIN:$<TARGET_OBJECTS:eot_native_core>,\n>\n")
if(EXISTS "${EOT_ROOT}/out/reports/native-shader-merged.json")
    file(READ "${EOT_ROOT}/out/reports/native-shader-merged.json" _cache_receipt)
    string(JSON _cache_sha GET "${_cache_receipt}" cache_sha256)
    string(JSON _cache_count GET "${_cache_receipt}" entries)
    file(SHA256 "${EOT_ROOT}/out/native/shader_cache.cpp" _cache_actual)
    if(NOT _cache_actual STREQUAL _cache_sha OR NOT _cache_count EQUAL 14398)
        message(FATAL_ERROR "Native shader cache differs from its verified full-disc receipt")
    endif()

    file(READ "${EOT_ROOT}/out/reports/native-shader-embedding.json" _embedding_receipt)
    string(JSON _meta_sha GET "${_embedding_receipt}" metadata_sha256)
    string(JSON _blob_sha GET "${_embedding_receipt}" compressed_binary_sha256)
    string(JSON _source_sha GET "${_embedding_receipt}" source_cache_sha256)
    file(SHA256 "${EOT_ROOT}/out/native/shader_cache_switch.cpp" _meta_actual)
    file(SHA256 "${EOT_ROOT}/out/native/shader_spirv.zst" _blob_actual)
    if(NOT _meta_sha STREQUAL _meta_actual OR NOT _blob_sha STREQUAL _blob_actual
        OR NOT _source_sha STREQUAL _cache_actual)
        message(FATAL_ERROR "Switch native cache embedding differs from its validated receipt")
    endif()
    enable_language(ASM)
    set(_cache_asm "${CMAKE_CURRENT_BINARY_DIR}/native-switch/shader_blob.S")
    set(_cache_asm_text ".section .rodata.g_compressedSpirvCache,\"a\",%progbits\n.balign 16\n.global g_compressedSpirvCache\n.type g_compressedSpirvCache,%object\ng_compressedSpirvCache:\n.incbin \"${EOT_ROOT}/out/native/shader_spirv.zst\"\n.size g_compressedSpirvCache, .-g_compressedSpirvCache\n.section .note.GNU-stack,\"\",%progbits\n")
    file(WRITE "${_cache_asm}" "${_cache_asm_text}")
    add_library(eot_native_cache OBJECT "${EOT_ROOT}/out/native/shader_cache_switch.cpp" "${_cache_asm}")

    target_include_directories(eot_native_cache PRIVATE "${_eot_native_src}/gpu/shaders")
    target_compile_options(eot_native_cache PRIVATE -O0 -w)
    add_dependencies(eot_native_core eot_native_cache)
    file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/native-switch/cache-objects.txt"
        CONTENT "$<JOIN:$<TARGET_OBJECTS:eot_native_cache>,\n>\n")
endif()

