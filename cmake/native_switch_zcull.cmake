# Apply only reviewed edits to the already checked single-VMA consumer.
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_zcull.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _zcull_result OUTPUT_VARIABLE _zcull_output ERROR_VARIABLE _zcull_error)
if(NOT _zcull_result EQUAL 0)
    message(FATAL_ERROR "Native ZCULL adapter: ${_zcull_error}")
endif()
message(STATUS "${_zcull_output}")
list(REMOVE_ITEM _eot_native_sources "${_eot_native_src}/gpu/surfaces.cpp")
list(APPEND _eot_native_sources "${CMAKE_CURRENT_BINARY_DIR}/native-switch/surfaces.cpp")
target_include_directories(plume BEFORE PUBLIC "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    PRIVATE "${EOT_ROOT}/native")
