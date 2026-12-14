set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_native_pixel.py" "${EOT_ROOT}/native/pixel_specialization.cpp"
    "${EOT_ROOT}/native/pixel_specialization.h" "${EOT_ROOT}/native/postprocess_specialization.h"
    "${EOT_ROOT}/tools/prepare_native_postprocess.py")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_pixel.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _pixel_result OUTPUT_VARIABLE _pixel_out ERROR_VARIABLE _pixel_error)
if(NOT _pixel_result EQUAL 0)
    message(FATAL_ERROR "Pixel specialization adapter failed: ${_pixel_out}${_pixel_error}")
endif()
message(STATUS "${_pixel_out}")
list(REMOVE_ITEM _eot_native_sources "${_eot_native_src}/gpu/shaders/guest_shaders.cpp")
list(APPEND _eot_native_sources "${CMAKE_CURRENT_BINARY_DIR}/native-switch/guest_shaders.cpp"
    "${EOT_ROOT}/native/pixel_specialization.cpp")
