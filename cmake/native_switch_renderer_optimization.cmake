set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_native_renderer_optimization.py"
    "${EOT_ROOT}/native/renderer_barrier_policy.h" "${EOT_ROOT}/native/fps_meter.h")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_renderer_optimization.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _renderer_result OUTPUT_VARIABLE _renderer_out ERROR_VARIABLE _renderer_error)
if(NOT _renderer_result EQUAL 0)
    message(FATAL_ERROR "Renderer adapter failed: ${_renderer_out}${_renderer_error}")
endif()
message(STATUS "${_renderer_out}")
