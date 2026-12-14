# Use Horizon's accessible physical system counter for all native CPU timing.
# Generate a reviewed header override; preserve the pinned upstream source.
set(_eot_cpu "${_eot_native_src}/core/cpu.h")
file(READ "${_eot_cpu}" _cpu_text)
string(REPLACE "\r\n" "\n" _cpu_text "${_cpu_text}")
string(SHA256 _cpu_sha "${_cpu_text}")
if(NOT _cpu_sha STREQUAL "75b33c64b9a05f487813fb5c4e41c3849be55f8ed513701c166bad25d5e6eb60")
    message(FATAL_ERROR "Review changed CPU counter code before applying its Horizon adapter")
endif()
set(_cpu_before [=[
#include <cstdint>
]=])
set(_cpu_after [=[
#include <cstdint>
#if defined(__SWITCH__)
#include <switch/arm/counter.h>
#endif
]=])
string(REPLACE "${_cpu_before}" "${_cpu_after}" _cpu_text "${_cpu_text}")
set(_cpu_before [=[
inline uint64_t Timestamp() {
#if defined(__x86_64__) || defined(_M_X64)
]=])
set(_cpu_after [=[
inline uint64_t Timestamp() {
#if defined(__SWITCH__)
  return armGetSystemTick();
#elif defined(__x86_64__) || defined(_M_X64)
]=])
string(FIND "${_cpu_text}" "${_cpu_before}" _cpu_match)
if(_cpu_match LESS 0)
    message(FATAL_ERROR "Reviewed native CPU counter edit no longer matches")
endif()
string(REPLACE "${_cpu_before}" "${_cpu_after}" _cpu_text "${_cpu_text}")
file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/native-switch/core")
set(_cpu_adapted "${CMAKE_CURRENT_BINARY_DIR}/native-switch/core/cpu.h")
set(_cpu_changed TRUE)
if(EXISTS "${_cpu_adapted}")
    file(READ "${_cpu_adapted}" _cpu_previous)
    if(_cpu_previous STREQUAL _cpu_text)
        set(_cpu_changed FALSE)
    endif()
endif()
if(_cpu_changed)
    file(WRITE "${_cpu_adapted}" "${_cpu_text}")
endif()
