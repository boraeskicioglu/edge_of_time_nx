# One VMA implementation for the complete native executable.
# The SDK already implements 3.3.0. Do not inline Plume's 3.2.1 internals
# into calls that the linker can bind to SDK functions with a different ABI.
set(_plume_original "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/plume/plume_vulkan.cpp")
file(READ "${_plume_original}" _plume_text)
string(REPLACE "\r\n" "\n" _plume_text "${_plume_text}")
string(SHA256 _plume_hash "${_plume_text}")
if(NOT _plume_hash STREQUAL "dd2cd503e2ae9740c929c5fc982064633f8b4ab340e829b531721ad82609bf7a")
    message(FATAL_ERROR "Review changed Plume Vulkan code before applying the single-VMA adapter")
endif()
set(_sdk_vma_dir "${EOT_ROOT}/sources/sa2-nx/sdk/thirdparty/vulkan-memory-allocator/include")
file(READ "${_sdk_vma_dir}/vk_mem_alloc.h" _sdk_vma_text)
string(REPLACE "\r\n" "\n" _sdk_vma_text "${_sdk_vma_text}")
string(SHA256 _sdk_vma_hash "${_sdk_vma_text}")
if(NOT _sdk_vma_hash STREQUAL "90ce12fc4a2466235a09ae02905dd0c13aee80c1bbf11b331ab61230c2ceb112")
    message(FATAL_ERROR "Review changed SDK VMA API before building its Plume consumer")
endif()
set(_plume_before [=[
#define VMA_IMPLEMENTATION
]=])
set(_plume_after [=[
// VMA 3.3.0 is implemented once by the SDK. Use its public C API.
]=])
string(FIND "${_plume_text}" "${_plume_before}" _plume_match)
if(_plume_match LESS 0)
    message(FATAL_ERROR "Reviewed Plume VMA implementation edit no longer matches")
endif()
string(REPLACE "${_plume_before}" "${_plume_after}" _plume_text "${_plume_text}")
set(_plume_adapted "${CMAKE_CURRENT_BINARY_DIR}/native-switch/plume_vulkan.cpp")
file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/native-switch")
set(_plume_changed TRUE)
if(EXISTS "${_plume_adapted}")
    file(READ "${_plume_adapted}" _plume_previous)
    if(_plume_previous STREQUAL _plume_text)
        set(_plume_changed FALSE)
    endif()
endif()
if(_plume_changed)
    file(WRITE "${_plume_adapted}" "${_plume_text}")
endif()
get_target_property(_plume_sources plume SOURCES)
list(REMOVE_ITEM _plume_sources plume_vulkan.cpp)
list(APPEND _plume_sources "${_plume_adapted}")
set_property(TARGET plume PROPERTY SOURCES "${_plume_sources}")
# Plume and every header consumer see precisely the SDK's public VMA API.
target_include_directories(plume BEFORE PUBLIC "${_sdk_vma_dir}")
file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/native-switch/plume-library.txt"
    CONTENT "$<TARGET_FILE:plume>\n")
