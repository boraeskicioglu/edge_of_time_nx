"""EOT's generated HLSL -> UBO-only SPIR-V -> deko3d GLSL -> DKSH.

Separate private outputs; does not modify the Vulkan cache or translator.
Uses banjo-nx/SA2's checked GLSL conversion and patched UAM, pinned in
config/deko3d-sources.json. Unsupported resources fail closed.
"""
from pathlib import Path
import argparse, hashlib, importlib.util, json, re, struct, subprocess

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / 'sources/research/sa2-deko'
DXC = ROOT / 'sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/dxc-bin/bin/x64/dxc.exe'
CROSS = ROOT / 'out/deko-tools/spirv-cross/spirv-cross.exe'
UAM = ROOT / 'out/deko-tools/uam/uam.exe'
VAL = ROOT / 'out/spirv-tools-host/tools/spirv-val.exe'

UBOS = '''
// Full current + previous float files; shared offsets stay exactly EOT's.
struct DkFloatFile { float4 v[512]; };
struct DkSharedFile { uint4 v[59]; };
[[vk::binding(0, 5)]] ConstantBuffer<DkFloatFile> g_UboVertex;
[[vk::binding(0, 6)]] ConstantBuffer<DkFloatFile> g_UboPixel;
[[vk::binding(0, 7)]] ConstantBuffer<DkSharedFile> g_UboShared;
float4 EotVertexFloat(uint index) { return g_UboVertex.v[index]; }
float4 EotPixelFloat(uint index) { return g_UboPixel.v[index]; }
uint EotSharedUint(uint offset) { return g_UboShared.v[offset / 16][(offset % 16) / 4]; }
uint4 EotSharedUint4(uint offset) { return g_UboShared.v[offset / 16]; }
'''

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def run(args):
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True)
    if p.returncode: raise RuntimeError(f'{args[0]}: {p.stdout}\n{p.stderr}')
    return p.stdout + p.stderr

def bridge_hlsl(text):
    """Rewrite only typed constant-file loads, leaving arithmetic/fetch code alone."""
    text = text.replace('\r\n', '\n')
    # The existing UBO translator writes both UBO and address fallbacks. Replace
    # that helper block as a unit, so no inactive BDA path survives into DXC.
    text, helpers = re.subn(r'// EOT uses descriptor set 4.*?\nuint4 EotSharedUint4\(uint offset\) \{.*?\n\}', '', text, flags=re.S)
    if helpers > 1: raise ValueError('duplicate EOT UBO helpers')
    text, structures = re.subn(r'struct PushConstants\s*\{.*?\};\s*\[\[vk::push_constant\]\] ConstantBuffer<PushConstants> g_PushConstants;', UBOS, text, count=1, flags=re.S)
    if structures != 1: raise ValueError('unrecognized EOT push-constant ABI')
    # Balanced arguments: relative constant indexing contains nested min().
    pattern = re.compile(r'vk::RawBufferLoad<(float4|float2|float|uint4|uint)>\(')
    at = 0
    while (m := pattern.search(text, at)):
        begin = m.end(); end = begin; depth = 1
        while depth and end < len(text):
            depth += (text[end] == '(') - (text[end] == ')'); end += 1
        if depth: raise ValueError('unbalanced RawBufferLoad')
        args = text[begin:end-1]
        a = re.fullmatch(r'g_PushConstants\.(VertexShaderConstants|PixelShaderConstants|SharedConstants)\s*\+\s*(.*)', args, re.S)
        if not a: raise ValueError('unsupported raw load: ' + args)
        field, offset = a.groups(); typ = m[1]
        if field == 'SharedConstants':
            if typ == 'uint': expr = f'EotSharedUint({offset})'
            elif typ == 'uint4': expr = f'EotSharedUint4({offset})'
            elif typ == 'float4': expr = f'asfloat(EotSharedUint4({offset}))'
            elif typ == 'float': expr = f'asfloat(EotSharedUint({offset}))'
            else: expr = f'asfloat(uint2(EotSharedUint({offset}), EotSharedUint(({offset}) + 4)))'
        else:
            if typ != 'float4' or not offset.endswith(', 0x10'):
                raise ValueError('unsupported float-file load: ' + args)
            offset = offset[:-6]
            name = 'Vertex' if field.startswith('Vertex') else 'Pixel'
            expr = f'g_Ubo{name}.v[({offset}) / 16]'
        text = text[:m.start()] + expr + text[end:]; at = m.start() + len(expr)
    # The replaced struct and loads must account for every physical address use.
    if 'g_PushConstants' in text or 'RawBufferLoad' in text:
        raise ValueError('unconverted buffer address')
    return text

def validate_spirv(p):
    words = struct.unpack('<'+'I'*(p.stat().st_size//4), p.read_bytes())
    caps = []; pos = 5
    while pos < len(words):
        count, op = words[pos] >> 16, words[pos] & 65535
        if not count or pos + count > len(words): raise ValueError('bad SPIR-V')
        if op == 17: caps.append(words[pos+1])
        if op == 32 and words[pos+2] in (9, 5349):
            raise ValueError('push/physical pointer remains')
        pos += count
    if any(c not in (0, 1, 28, 29, 30, 43, 44, 45, 46, 49, 50, 5301, 5302, 5307) for c in caps):
        # Descriptor arrays are an intermediate representation only: conversion
        # below must resolve every access into the fixed-binding metadata.
        raise ValueError('unsupported SPIR-V capabilities ' + str(caps))
    run([VAL, '--target-env', 'vulkan1.2', p])
    return caps

def convert_one(source, output, stage, specs):
    spec = importlib.util.spec_from_file_location('deko3d_glsl', REF/'tools/deko3d_glsl.py')
    converter = importlib.util.module_from_spec(spec); spec.loader.exec_module(converter)
    output.mkdir(parents=True, exist_ok=True)
    hlsl = output/(source.stem+'.dk.hlsl'); spv=output/(source.stem+'.spv')
    vk = output/(source.stem+'.vk.glsl'); glsl=output/(source.stem+'.glsl')
    hlsl.write_text(bridge_hlsl(source.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')
    run([DXC, '-spirv', '-T', 'ps_6_0' if stage=='frag' else 'vs_6_0', '-E', 'shaderMain',
         '-HV', '2021', '-DREEOT_RECOMP', '-fvk-use-dx-layout', '-all-resources-bound', '-Fo', spv, hlsl])
    caps = validate_spirv(spv)
    run([CROSS, spv, '--version', '460', '--vulkan-semantics', '--relax-nan-checks', '--output', vk])
    text, notes = converter.convert(vk.read_text(encoding='utf-8'), stage, converter.DEFAULT_UBO_MAP, 'handle')
    # UAM's dynamic vec4 component indexing is unsafe. Select the component
    # explicitly instead of accepting a driver-dependent .x load.
    text = text.replace('return v[i];', 'return i == 0u ? v.x : i == 1u ? v.y : i == 2u ? v.z : v.w;')
    glsl.write_text(text, encoding='utf-8', newline='\n')
    variants=[]
    for value in specs:
        variant = output/(source.stem+f'-spec{value}.glsl')
        variant.write_text(text.replace('\n', '\n'+converter.variant_header({0:value}), 1), encoding='utf-8', newline='\n')
        dksh=variant.with_suffix('.dksh'); log=run([UAM,'-s',stage,'-o',dksh,variant])
        if dksh.read_bytes()[:4] != b'DKSH': raise ValueError('invalid DKSH')
        variants.append({'spec':value,'file':str(dksh.relative_to(ROOT)),'bytes':dksh.stat().st_size,
                         'sha256':sha(dksh),'log':log})
    metadata=next(line for line in text.splitlines() if line.startswith('// banjo-dk'))
    if re.search(r'\btex=1\b',metadata): raise ValueError('unresolved bindless texture access: '+metadata)
    return {'source':str(source.relative_to(ROOT)), 'source_sha256':sha(source), 'stage':stage,
            'spirv_capabilities':caps, 'bindings':metadata, 'variants':variants, 'notes':notes}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--input',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);ap.add_argument('--stage',choices=['vert','frag'],required=True)
    ap.add_argument('--spec',type=int,nargs='+',default=[0]);a=ap.parse_args()
    result=convert_one(a.input.resolve(),a.output.resolve(),a.stage,a.spec)
    (a.output/'report.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))

if __name__=='__main__': main()
