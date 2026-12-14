cmake_minimum_required(VERSION 3.25)
project(edge_of_time_nx VERSION 0.2.2 LANGUAGES C CXX)
if(NOT EOT_PLATFORM_SWITCH)
    message(FATAL_ERROR "Use -DCMAKE_TOOLCHAIN_FILE=cmake/switch.cmake")
endif()
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
find_program(NACPTOOL nacptool HINTS "${DEVKITPRO}/tools/bin" NO_DEFAULT_PATH REQUIRED)
find_program(ELF2NRO elf2nro HINTS "${DEVKITPRO}/tools/bin" NO_DEFAULT_PATH REQUIRED)
function(eot_add_nro target output title version)
    set_target_properties(${target} PROPERTIES OUTPUT_NAME "${output}.elf")
    target_compile_options(${target} PRIVATE -Wall -Wextra)
    target_link_options(${target} PRIVATE "-Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/${output}.map")
    add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/${output}.nacp"
        COMMAND "${NACPTOOL}" --create "${title}" "EOT NX contributors" "${version}"
                "${CMAKE_CURRENT_BINARY_DIR}/${output}.nacp" VERBATIM)
    add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/${output}.nro"
        COMMAND "${ELF2NRO}" "$<TARGET_FILE:${target}>" "${CMAKE_CURRENT_BINARY_DIR}/${output}.nro"
                "--nacp=${CMAKE_CURRENT_BINARY_DIR}/${output}.nacp"
                "--icon=${DEVKITPRO}/libnx/default_icon.jpg"
        DEPENDS ${target} "${CMAKE_CURRENT_BINARY_DIR}/${output}.nacp" VERBATIM)
    add_custom_target(${target}_nro ALL DEPENDS "${CMAKE_CURRENT_BINARY_DIR}/${output}.nro")
endfunction()
# Platform diagnostics only; no guest game code is run.
add_executable(eot_nx_probe app/switch_probe.cpp)
target_link_libraries(eot_nx_probe PRIVATE nx)
eot_add_nro(eot_nx_probe eot-nx-probe "Edge of Time NX - Platform Probe" "0.1.0")

option(EOT_BUILD_PLUME_CHECK "Cross-compile the patched Plume Vulkan backend" OFF)
option(EOT_BUILD_GPU_PROBE "Link the Plume/NVK device diagnostic NRO" OFF)
set(EOT_NVK_SDK "${CMAKE_CURRENT_SOURCE_DIR}/out/mesa/sdk" CACHE PATH "Static Horizon NVK SDK")
if(EOT_BUILD_PLUME_CHECK OR EOT_BUILD_GPU_PROBE)
    set(PLUME_SWITCH_ENABLED ON CACHE BOOL "" FORCE)
    set(PLUME_SWITCH_VOLK_DIR "${CMAKE_CURRENT_SOURCE_DIR}/sources/volk-switch" CACHE PATH "Namespaced Volk")
    set(PLUME_SDL_VULKAN_ENABLED OFF CACHE BOOL "" FORCE)
    add_subdirectory(sources/EdgeOfTimeRecomp/thirdparty/plume plume)
endif()
if(EOT_BUILD_GPU_PROBE)
    if(NOT EXISTS "${EOT_NVK_SDK}/lib/libvulkan.a")
        message(FATAL_ERROR "Build NVK first; missing ${EOT_NVK_SDK}/lib/libvulkan.a")
    endif()
    add_library(eot_nvk STATIC IMPORTED)
    set_target_properties(eot_nvk PROPERTIES IMPORTED_LOCATION "${EOT_NVK_SDK}/lib/libvulkan.a")
    add_executable(eot_nx_gpu_probe app/switch_gpu_probe.cpp app/gpu_diagnostics.cpp)
    target_compile_options(eot_nx_gpu_probe PRIVATE -g1 -fno-omit-frame-pointer)
    # Mesa's real merged driver archive includes its NAK shader compiler.
    # Use the existing devkitPro portlibs for Mesa's external dependencies.
    target_link_libraries(eot_nx_gpu_probe PRIVATE plume
        "-Wl,--start-group" eot_nvk "${EOT_NVK_SDK}/lib/libexpat.a" "${EOT_NVK_SDK}/lib/libzstd.a" "${EOT_NVK_SDK}/lib/libz.a" nx m "-Wl,--end-group")
    eot_add_nro(eot_nx_gpu_probe eot-nx-gpu-probe "Edge of Time NX - GPU Probe" "0.2.2")
endif()
include(cmake/static_guest_module.cmake)
