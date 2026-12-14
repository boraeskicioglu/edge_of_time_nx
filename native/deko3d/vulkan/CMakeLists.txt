cmake_minimum_required(VERSION 3.25)
project(eot_nvk_validation LANGUAGES C CXX)
get_filename_component(EOT_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
if(NOT EOT_PLATFORM_SWITCH)
    message(FATAL_ERROR "Use cmake/switch.cmake")
endif()
set(CMAKE_CXX_STANDARD 23)
set(PLUME_SWITCH_ENABLED ON CACHE BOOL "" FORCE)
set(PLUME_SWITCH_VOLK_DIR "${EOT_ROOT}/sources/volk-switch" CACHE PATH "" FORCE)
set(PLUME_SDL_VULKAN_ENABLED OFF CACHE BOOL "" FORCE)
add_subdirectory("${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/plume" plume)
set(_nvk "${EOT_ROOT}/out/mesa/sdk")
add_executable(eot_nvk_validation "${EOT_ROOT}/native/deko3d/validation.cpp")
target_compile_definitions(eot_nvk_validation PRIVATE EOT_VALIDATION_NVK=1)
target_compile_options(eot_nvk_validation PRIVATE -O2 -g1 -fno-omit-frame-pointer)
target_include_directories(eot_nvk_validation PRIVATE "${EOT_ROOT}/native" "${EOT_ROOT}/out/deko-validation-input")
target_link_libraries(eot_nvk_validation PRIVATE plume "-Wl,--start-group"
    "${_nvk}/lib/libvulkan.a" "${_nvk}/lib/libexpat.a" "${_nvk}/lib/libzstd.a" "${_nvk}/lib/libz.a" nx m "-Wl,--end-group")
target_link_options(eot_nvk_validation PRIVATE "-Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/eot-nvk-validation.map")
set_target_properties(eot_nvk_validation PROPERTIES OUTPUT_NAME "eot-nvk-validation.elf")
add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/eot-nvk-validation.nro"
    COMMAND "${DEVKITPRO}/tools/bin/nacptool${_nx_suffix}" --create "EOT NVK Validation" "EOT NX contributors" "0.1.1" "${CMAKE_CURRENT_BINARY_DIR}/eot-nvk-validation.nacp"
    COMMAND "${DEVKITPRO}/tools/bin/elf2nro${_nx_suffix}" "$<TARGET_FILE:eot_nvk_validation>" "${CMAKE_CURRENT_BINARY_DIR}/eot-nvk-validation.nro"
        "--nacp=${CMAKE_CURRENT_BINARY_DIR}/eot-nvk-validation.nacp" "--icon=${DEVKITPRO}/libnx/default_icon.jpg"
    DEPENDS eot_nvk_validation VERBATIM)
add_custom_target(eot_nvk_validation_nro DEPENDS "${CMAKE_CURRENT_BINARY_DIR}/eot-nvk-validation.nro")
