# Adapted from sa2-nx app/CMakeLists.txt (ChanseyIsTheBest, GPL-3.0).
# Call after rexglue_setup_target(), using the SDK fork with static_modules.h.
function(eot_link_guest_module host module)
    if(NOT TARGET ${host} OR NOT TARGET ${module})
        message(FATAL_ERROR "Missing host or guest module target")
    endif()
    get_target_property(_type ${module} TYPE)
    if(NOT _type STREQUAL "STATIC_LIBRARY")
        message(FATAL_ERROR "${module} must be STATIC on Horizon; adjust dll_targets_cmake.inja before codegen")
    endif()
    set_target_properties(${module} PROPERTIES CXX_VISIBILITY_PRESET hidden INTERPROCEDURAL_OPTIMIZATION OFF)
    # ld -r/objcopy require machine code, not GCC LTO bytecode.
    target_compile_options(${module} PRIVATE -fno-lto -ffp-contract=off -fno-strict-aliasing)
    get_filename_component(_bin "${CMAKE_CXX_COMPILER}" DIRECTORY)
    if(CMAKE_HOST_WIN32)
        set(_suffix .exe)
    else()
        set(_suffix "")
    endif()
    set(_object "${CMAKE_CURRENT_BINARY_DIR}/${module}_linked.o")
    add_custom_command(OUTPUT "${_object}"
        COMMAND "${_bin}/aarch64-none-elf-ld${_suffix}" -r --force-group-allocation
                -o "${_object}.tmp" --whole-archive $<TARGET_FILE:${module}> --no-whole-archive
        COMMAND "${CMAKE_OBJCOPY}" --localize-hidden
                --redefine-sym "ReXModule_Register=ReXModule_Register_${module}"
                --redefine-sym "ReXModule_GetImageInfo=ReXModule_GetImageInfo_${module}"
                "${_object}.tmp" "${_object}"
        DEPENDS ${module} VERBATIM)
    set_source_files_properties("${_object}" PROPERTIES EXTERNAL_OBJECT TRUE GENERATED TRUE)
    set(_registry "${CMAKE_CURRENT_BINARY_DIR}/${module}_static_registry.cpp")
    file(WRITE "${_registry}"
"#include <rex/system/static_modules.h>
extern \"C\" void ReXModule_Register_${module}(rex::runtime::IModuleRegistrar*);
extern \"C\" const rex::PPCImageInfo* ReXModule_GetImageInfo_${module}();
namespace {
const bool registered = [] {
  rex::system::RegisterStaticModule(\"${module}\", ReXModule_Register_${module}, ReXModule_GetImageInfo_${module});
  return true;
}();
}
")
    target_sources(${host} PRIVATE "${_object}" "${_registry}")
endfunction()
