set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_native_uniforms.py" "${EOT_ROOT}/native/shader_uniforms.cpp")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_uniforms.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _uniform_result OUTPUT_VARIABLE _uniform_out ERROR_VARIABLE _uniform_error)
if(NOT _uniform_result EQUAL 0)
    message(FATAL_ERROR "Uniform adapter failed: ${_uniform_out}${_uniform_error}")
endif()
message(STATUS "${_uniform_out}")
list(REMOVE_ITEM _eot_native_sources "${_eot_native_src}/gpu/draw.cpp")
list(APPEND _eot_native_sources "${CMAKE_CURRENT_BINARY_DIR}/native-switch/draw.cpp")
