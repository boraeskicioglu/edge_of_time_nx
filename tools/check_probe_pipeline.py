"""Check the actual probe setup through the pinned Plume blend conversions, without a GPU."""
from pathlib import Path
import argparse
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]

def function_body(text, signature):
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cxx", required=True, type=Path, help="Host C++ compiler, not devkitA64")
    args = parser.parse_args()
    plume = ROOT / "sources/EdgeOfTimeRecomp/thirdparty/plume"
    backend = (plume / "plume_vulkan.cpp").read_text(encoding="utf-8")
    converters = "\n".join(function_body(backend, signature) for signature in (
        "static VkBlendFactor toVk(RenderBlend blend)",
        "static VkBlendOp toVk(RenderBlendOperation operation)"))
    probe = (ROOT / "app/switch_gpu_probe.cpp").read_text(encoding="utf-8")
    start = probe.index("RenderGraphicsPipelineDesc pipelineDesc{};")
    end = probe.index('Checkpoint("NVK / NAK graphics pipeline compilation");', start)
    # Compile the production setup verbatim; the unused GPU handles are null stubs.
    setup = probe[start:end]
    fixture = r'''// Generated excerpts retain Plume's MIT license; see sources/EdgeOfTimeRecomp/thirdparty/plume/LICENSE.
#include "plume_render_interface_types.h"
#include <vulkan/vulkan.h>
#include <cstdio>
using namespace plume;
''' + converters + r'''
template<class T> struct Stub { T* get() const { return nullptr; } };
RenderGraphicsPipelineDesc actual_setup() {
    Stub<RenderPipelineLayout> layout;
    Stub<RenderShader> vertex, fragment;
''' + setup + r'''
    return pipelineDesc;
}
bool valid_equations(const RenderBlendDesc& b) {
    for (auto value : {toVk(b.srcBlend), toVk(b.dstBlend), toVk(b.srcBlendAlpha), toVk(b.dstBlendAlpha)})
        if (value < VK_BLEND_FACTOR_ZERO || value > VK_BLEND_FACTOR_ONE_MINUS_SRC1_ALPHA) return false;
    for (auto value : {toVk(b.blendOp), toVk(b.blendOpAlpha)})
        if (value < VK_BLEND_OP_ADD || value > VK_BLEND_OP_MAX) return false;
    return true;
}
int main() {
    // Negative control: the old default produces MAX_ENUM in Release, matching the first-draw failure.
    if (valid_equations(RenderBlendDesc{})) return 1;
    const auto desc = actual_setup();
    if (desc.renderTargetCount != 1 || desc.renderTargetFormat[0] != RenderFormat::B8G8R8A8_UNORM) return 2;
    const auto& b = desc.renderTargetBlend[0];
    if (!valid_equations(b)) {
        std::puts("FAIL: probe emits unsupported blend factors/operations to NVK");
        return 3;
    }
    if (b.blendEnabled || b.renderTargetWriteMask != static_cast<uint8_t>(RenderColorWriteEnable::ALL)) return 4;
    if (toVk(b.srcBlend) != VK_BLEND_FACTOR_ONE || toVk(b.dstBlend) != VK_BLEND_FACTOR_ZERO ||
        toVk(b.blendOp) != VK_BLEND_OP_ADD || toVk(b.srcBlendAlpha) != VK_BLEND_FACTOR_ONE ||
        toVk(b.dstBlendAlpha) != VK_BLEND_FACTOR_ZERO || toVk(b.blendOpAlpha) != VK_BLEND_OP_ADD) return 5;
    if (!valid_equations(RenderBlendDesc::AlphaBlend())) return 6;
    std::puts("PASS: actual probe setup / Plume Release translation uses valid opaque blend equations");
    std::puts("PASS: old default is rejected; alpha blend translation remains valid");
    return 0;
}
'''
    output = ROOT / "out/validation"
    output.mkdir(parents=True, exist_ok=True)
    cpp = output / "probe_pipeline_check.cpp"
    exe = output / ("probe_pipeline_check.exe" if os.name == "nt" else "probe_pipeline_check")
    cpp.write_text(fixture, encoding="utf-8")
    env = os.environ.copy()
    env["PATH"] = str(args.cxx.resolve().parent) + os.pathsep + env.get("PATH", "")
    subprocess.run([str(args.cxx.resolve()), "-std=c++23", "-DNDEBUG", "-O2",
                    "-I" + str(plume), "-I" + str(plume / "contrib/Vulkan-Headers/include"),
                    str(cpp), "-o", str(exe)], env=env, check=True)
    subprocess.run([str(exe)], env=env, check=True)

if __name__ == "__main__":
    main()
