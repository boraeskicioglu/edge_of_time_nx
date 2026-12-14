"""Checked copy of the pinned compiler: profiled vertex/pixel constants in set 5, BDA fallback."""
from pathlib import Path
import argparse, hashlib, json
ROOT = Path(__file__).resolve().parents[1]
XENOS = ROOT / 'sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/XenosRecomp'
PINS = {'shader_common.h': '0f132ee083b9b34a707b868bb497885a782e75e2404896e7ca8736cb69849b67',
        'shader_recompiler.cpp': 'd04730871dd3ebd207d0c297b36000f81a63e4169592f8e543e42b7ad63dc265'}
PIXEL_HOT = ['d23c574447abd1a5', '9613feebc54f4ee4', 'bdf5858ac248e242', '50bdedc5bcc89dc6',
       '50f25369019bef94', 'c8424867603e0879', '5c03abb250a80496', '0a4ecbdf8897e62e',
       'e813e10eee963ee7', '389ca84098def337']
VERTEX_HOT = ['87563e606b2464d1', 'b69a10d0f554fe63', '1d65b2c9572d6cba', '25f06ed4a221512b',
              '398745e7634e39f5', '77d9418a2f466795', '7c1bcba2e929a740', 'f907925c2ce03a75',
              '72fb9e53060cb09c', '1cef8e7d57b7cd6c']
# Native026: observed top shader pairs in the dense stock-clock fight.
PIXEL_HOT += ['586136533f2f9f06','dfc5f2d62afaa340','079f7acda2568328','35c3a902c671cfee']
VERTEX_HOT += ['d9207c12296b87df','c8e7cf109e3fcaa9','53f7ed24a9d4f5f5',
               '8811befdabf710e2','84fb15cfd88ae4fb','98a0ef0fdcf6c21b','d2379a6b01321e05']
HOT = PIXEL_HOT + VERTEX_HOT

def edit(s, old, new, count=1):
    if s.count(old) != count: raise ValueError('Changed uniform adapter anchor: ' + old[:100])
    return s.replace(old, new)
def write(p, s):
    if not p.exists() or p.read_text(encoding='utf-8') != s:
        p.write_text(s, encoding='utf-8', newline='\n')
def prepare(out):
    texts = {}
    for name, pin in PINS.items():
        s = (XENOS / name).read_text(encoding='utf-8')
        if hashlib.sha256(s.encode()).hexdigest() != pin: raise ValueError('Unreviewed compiler ' + name)
        texts[name] = s
    common = texts['shader_common.h']
    common = edit(common, '#define SPEC_CONSTANT_ALPHA_TEST        (1 << 1)',
                  '#define SPEC_CONSTANT_ALPHA_TEST        (1 << 1)\n#define SPEC_CONSTANT_EOT_SHADER_UBO     (1 << 8)')
    spec = '[[vk::constant_id(0)]] const uint g_SpecConstants = 0;\n\n#define g_SpecConstants() g_SpecConstants'
    common = edit(common, spec, '')
    helpers = spec + """

// EOT uses descriptor set 4 for Texture1D. Preserve that ABI.
struct EotVertexUniforms { float4 values[256]; };
struct EotPixelUniforms { float4 values[224]; };
struct EotSharedUniforms { uint4 values[59]; };
[[vk::binding(0, 5)]] ConstantBuffer<EotVertexUniforms> g_EotVertexUniforms;
[[vk::binding(1, 5)]] ConstantBuffer<EotPixelUniforms> g_EotPixelUniforms;
[[vk::binding(2, 5)]] ConstantBuffer<EotSharedUniforms> g_EotSharedUniforms;
float4 EotVertexFloat(uint index) {
    [branch] if (g_SpecConstants & SPEC_CONSTANT_EOT_SHADER_UBO)
        return g_EotVertexUniforms.values[index];
    return vk::RawBufferLoad<float4>(g_PushConstants.VertexShaderConstants + index * 16, 0x10);
}
float4 EotPixelFloat(uint index) {
    [branch] if (g_SpecConstants & SPEC_CONSTANT_EOT_SHADER_UBO)
        return g_EotPixelUniforms.values[index];
    return vk::RawBufferLoad<float4>(g_PushConstants.PixelShaderConstants + index * 16, 0x10);
}
uint EotSharedUint(uint offset) {
    [branch] if (g_SpecConstants & SPEC_CONSTANT_EOT_SHADER_UBO)
        return g_EotSharedUniforms.values[offset / 16][(offset % 16) / 4];
    return vk::RawBufferLoad<uint>(g_PushConstants.SharedConstants + offset);
}
uint4 EotSharedUint4(uint offset) {
    [branch] if (g_SpecConstants & SPEC_CONSTANT_EOT_SHADER_UBO)
        return g_EotSharedUniforms.values[offset / 16];
    return vk::RawBufferLoad<uint4>(g_PushConstants.SharedConstants + offset);
}
"""
    common = edit(common, '[[vk::push_constant]] ConstantBuffer<PushConstants> g_PushConstants;',
                  '[[vk::push_constant]] ConstantBuffer<PushConstants> g_PushConstants;\n' + helpers)
    for offset in (352, 368, 372, 376, 380, 384, 388, 392, 396):
        common = edit(common, f'vk::RawBufferLoad<uint>(g_PushConstants.SharedConstants + {offset})', f'EotSharedUint({offset})')
    common = edit(common, 'vk::RawBufferLoad<uint>(g_PushConstants.SharedConstants + 320 + (i)*4)', 'EotSharedUint(320 + (i)*4)')
    common = edit(common, 'vk::RawBufferLoad<float2>(g_PushConstants.SharedConstants + 356)', 'asfloat(uint2(EotSharedUint(356), EotSharedUint(360)))')
    common = edit(common, 'vk::RawBufferLoad<float>(g_PushConstants.SharedConstants + 364)', 'asfloat(EotSharedUint(364))')
    common = edit(common, 'vk::RawBufferLoad<uint4>(g_PushConstants.SharedConstants + 400 + (i)*16)', 'EotSharedUint4(400 + (i)*16)')
    for offset in (912, 928):
        common = edit(common, f'vk::RawBufferLoad<float4>(g_PushConstants.SharedConstants + {offset})', f'asfloat(EotSharedUint4({offset}))')
    cpp = texts['shader_recompiler.cpp']
    cpp = edit(cpp, '    isPixelShader = (shaderContainer->flags & 0x1) == 0;',
               '    isPixelShader = (shaderContainer->flags & 0x1) == 0;\n    specConstantsMask |= SPEC_CONSTANT_EOT_SHADER_UBO;')
    cpp = edit(cpp, 'println("#define {}(INDEX) select((INDEX) < {}, vk::RawBufferLoad<float4>(g_PushConstants.{}ShaderConstants + ({} + min(INDEX, {})) * 16, 0x10), 0.0)",\n                    constantName, tailCount, shaderName, constantInfo->registerIndex.get(), tailCount - 1);',
        'println("#define {}(INDEX) select((INDEX) < {}, Eot{}Float({} + min(INDEX, {})), 0.0)",\n                    constantName, tailCount, shaderName, constantInfo->registerIndex.get(), tailCount - 1);')
    cpp = edit(cpp, 'println("#define {} vk::RawBufferLoad<float4>(g_PushConstants.{}ShaderConstants + {}, 0x10)",\n                    constantName, shaderName, constantInfo->registerIndex * 16);',
        'println("#define {} Eot{}Float({})", constantName, shaderName, constantInfo->registerIndex.get());')
    cpp = edit(cpp, 'vk::RawBufferLoad<uint>(g_PushConstants.SharedConstants + {})', 'EotSharedUint({})', count=4)
    out.mkdir(parents=True, exist_ok=True)
    write(out/'shader_common.h', common);write(out/'shader_recompiler.cpp', cpp)
    write(out/'adapter.json', json.dumps({'upstream_sha256':PINS,'adapted_sha256':
        {n:hashlib.sha256(s.encode()).hexdigest() for n,s in [('shader_common.h',common),('shader_recompiler.cpp',cpp)]},
        'pixel_hashes':PIXEL_HOT,'vertex_hashes':VERTEX_HOT,'set':5,'bindings':{'0':4096,'1':3584,'2':944},'specialization_bit':8,
        'legacy_BDA_path_retained':True},indent=2)+'\n')
    print('Checked vertex/pixel shader uniform adapter: set 5, bit 8; BDA fallback retained')
if __name__ == '__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True)
    prepare(ap.parse_args().output)
