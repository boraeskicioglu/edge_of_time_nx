set(REEOT_D3D12 OFF)
set(REEOT_DXC "${EOT_ROOT}/sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/dxc-bin/bin/x64/dxc.exe")
set(REEOT_GEN_DIR "${CMAKE_CURRENT_BINARY_DIR}/native-switch")
include("${EOT_ROOT}/sources/EdgeOfTimeRecomp/cmake/host_shaders.cmake")
set(REEOT_HLSL_DIR "${_eot_native_src}/gpu/shaders/hlsl")
foreach(shader IN ITEMS copy_vs imgui_vs)
    reeot_host_shader(eot_native_core ${shader} vs_6_0)
endforeach()
foreach(shader IN ITEMS blit_ps copy_depth_ps imgui_ps taa_ps
    velocity_resolve_2x_ps velocity_resolve_4x_ps velocity_resolve_8x_ps
    resolve_msaa_color_2x_ps resolve_msaa_color_4x_ps resolve_msaa_color_8x_ps
    resolve_msaa_depth_2x_ps resolve_msaa_depth_4x_ps resolve_msaa_depth_8x_ps)
    reeot_host_shader(eot_native_core ${shader} ps_6_0)
endforeach()
