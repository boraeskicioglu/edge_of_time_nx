set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${EOT_ROOT}/tools/prepare_native_stutter.py" "${EOT_ROOT}/native/pipeline_cache.cpp"
    "${EOT_ROOT}/native/pipeline_cache_file.h" "${EOT_ROOT}/out/mesa/sdk/lib/libvulkan.a")
execute_process(COMMAND "${EOT_NATIVE_PYTHON}" "${EOT_ROOT}/tools/prepare_native_stutter.py"
    --root "${EOT_ROOT}" --output "${CMAKE_CURRENT_BINARY_DIR}/native-switch"
    RESULT_VARIABLE _stutter_result OUTPUT_VARIABLE _stutter_out ERROR_VARIABLE _stutter_error)
if(NOT _stutter_result EQUAL 0)
    message(FATAL_ERROR "Stutter adapter failed: ${_stutter_out}${_stutter_error}")
endif()
message(STATUS "${_stutter_out}")
foreach(_unit pipeline_cache.cpp pso_records.cpp)
    list(REMOVE_ITEM _eot_native_sources "${_eot_native_src}/gpu/pipeline/${_unit}")
    list(APPEND _eot_native_sources "${CMAKE_CURRENT_BINARY_DIR}/native-switch/${_unit}")
endforeach()
