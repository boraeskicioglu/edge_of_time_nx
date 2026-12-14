set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EOT_ROOT}/tools/prepare_native_camera.py")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_camera.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _camera_result OUTPUT_VARIABLE _camera_out ERROR_VARIABLE _camera_error)
if(NOT _camera_result EQUAL 0)
    message(FATAL_ERROR "Secondary camera adapter failed: ${_camera_out}${_camera_error}")
endif()
message(STATUS "${_camera_out}")
