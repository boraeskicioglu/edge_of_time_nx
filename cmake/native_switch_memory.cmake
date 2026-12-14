# Reviewed retention constants only; preserve the upstream fence retirement paths.
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_memory.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _memory_result OUTPUT_VARIABLE _memory_output ERROR_VARIABLE _memory_error)
if(NOT _memory_result EQUAL 0)
    message(FATAL_ERROR "Native memory adapter: ${_memory_error}")
endif()
message(STATUS "${_memory_output}")
foreach(_unit frame_ring.cpp textures.cpp memory_report.cpp)
    list(REMOVE_ITEM _eot_native_sources "${_eot_native_src}/gpu/${_unit}")
    list(APPEND _eot_native_sources "${CMAKE_CURRENT_BINARY_DIR}/native-switch/${_unit}")
endforeach()