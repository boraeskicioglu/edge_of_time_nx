set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EOT_ROOT}/tools/prepare_native_swap.py")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_swap.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _swap_result OUTPUT_VARIABLE _swap_out ERROR_VARIABLE _swap_error)
if(NOT _swap_result EQUAL 0)
    message(FATAL_ERROR "Swap adapter failed: ${_swap_out}${_swap_error}")
endif()
message(STATUS "${_swap_out}")
list(REMOVE_ITEM _eot_native_sources "${_eot_native_src}/gpu/hooks/state.cpp")
list(APPEND _eot_native_sources "${CMAKE_CURRENT_BINARY_DIR}/native-switch/state.cpp")
set_source_files_properties("${CMAKE_CURRENT_BINARY_DIR}/native-switch/state.cpp" PROPERTIES
    COMPILE_OPTIONS "-include;${CMAKE_CURRENT_BINARY_DIR}/native-switch/disc_hook_aliases.h")

set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EOT_ROOT}/tools/prepare_native_sampler.py")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_sampler.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _sampler_result OUTPUT_VARIABLE _sampler_out ERROR_VARIABLE _sampler_error)
if(NOT _sampler_result EQUAL 0)
    message(FATAL_ERROR "Sampler adapter failed: ${_sampler_out}${_sampler_error}")
endif()
message(STATUS "${_sampler_out}")
