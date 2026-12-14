set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_native_postprocess.py"
    "${EOT_ROOT}/native/postprocess_specialization.h")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_postprocess.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _post_result OUTPUT_VARIABLE _post_out ERROR_VARIABLE _post_error)
if(NOT _post_result EQUAL 0)
    message(FATAL_ERROR "Postprocess adapter failed: ${_post_out}${_post_error}")
endif()
message(STATUS "${_post_out}")
