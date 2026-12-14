set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_native_gpu_budget.py" "${EOT_ROOT}/native/shadow_scale.h")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_gpu_budget.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _budget_result OUTPUT_VARIABLE _budget_out ERROR_VARIABLE _budget_error)
if(NOT _budget_result EQUAL 0)
    message(FATAL_ERROR "GPU budget adapter failed: ${_budget_out}${_budget_error}")
endif()
message(STATUS "${_budget_out}")
