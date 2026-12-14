cmake_minimum_required(VERSION 3.25)
project(eot_deko3d LANGUAGES C CXX)
get_filename_component(EOT_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)
if(NOT EOT_PLATFORM_SWITCH)
    message(FATAL_ERROR "Use cmake/switch.cmake; this target is separate from the Vulkan game")
endif()
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(DEKO_REFERENCE "${EOT_ROOT}/sources/research/sa2-deko" CACHE PATH "Pinned deko3d reference")
set(_plume "${DEKO_REFERENCE}/app/thirdparty/plume")
# Build only the deko3d backend. Never add this reference's Vulkan implementation
# or substitute its headers into the existing game target.
set(NX_ROOT "${DEVKITPRO}")
add_subdirectory("${DEKO_REFERENCE}/app/thirdparty/uam" uam)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
foreach(_unit IN ITEMS plume_deko3d_commands.cpp plume_deko3d.cpp plume_deko3d.h)
execute_process(COMMAND "${Python3_EXECUTABLE}" "${EOT_ROOT}/tools/prepare_deko_backend.py"
    --output "${CMAKE_CURRENT_BINARY_DIR}/generated/${_unit}" COMMAND_ERROR_IS_FATAL ANY)
endforeach()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_deko_backend.py" "${_plume}/plume_deko3d_commands.cpp" "${_plume}/plume_deko3d.cpp" "${_plume}/plume_deko3d.h")
add_library(eot_plume_deko3d STATIC
    "${CMAKE_CURRENT_BINARY_DIR}/generated/plume_deko3d.cpp" "${CMAKE_CURRENT_BINARY_DIR}/generated/plume_deko3d_commands.cpp")
target_include_directories(eot_plume_deko3d BEFORE PUBLIC "${CMAKE_CURRENT_BINARY_DIR}/generated" "${_plume}")
target_compile_options(eot_plume_deko3d PRIVATE -O2 -g1 -fno-strict-aliasing)
target_link_libraries(eot_plume_deko3d PUBLIC uamlib deko3dd nx m)
add_executable(eot_deko_validation validation.cpp)
target_include_directories(eot_deko_validation PRIVATE "${EOT_ROOT}/native" "${EOT_ROOT}/out/deko-validation-input")
target_link_libraries(eot_deko_validation PRIVATE eot_plume_deko3d)
target_compile_options(eot_deko_validation PRIVATE -O2 -g1 -fno-omit-frame-pointer)
target_link_options(eot_deko_validation PRIVATE "-Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/eot-deko-validation.map")
set_target_properties(eot_deko_validation PROPERTIES OUTPUT_NAME "eot-deko-validation.elf")
add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/eot-deko-validation.nro"
    COMMAND "${DEVKITPRO}/tools/bin/nacptool${_nx_suffix}" --create "EOT deko3d Validation" "EOT NX contributors" "0.1.1" "${CMAKE_CURRENT_BINARY_DIR}/eot-deko-validation.nacp"
    COMMAND "${DEVKITPRO}/tools/bin/elf2nro${_nx_suffix}" "$<TARGET_FILE:eot_deko_validation>" "${CMAKE_CURRENT_BINARY_DIR}/eot-deko-validation.nro"
        "--nacp=${CMAKE_CURRENT_BINARY_DIR}/eot-deko-validation.nacp" "--icon=${DEVKITPRO}/libnx/default_icon.jpg"
    DEPENDS eot_deko_validation VERBATIM)
add_custom_target(eot_deko_validation_nro DEPENDS "${CMAKE_CURRENT_BINARY_DIR}/eot-deko-validation.nro")
