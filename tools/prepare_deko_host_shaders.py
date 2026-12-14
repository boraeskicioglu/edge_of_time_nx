"""Port EOT's own present/resolve/UI/TAA shaders, separately from the game corpus."""
from pathlib import Path
import importlib.util,json,re
from eot_deko_shader_bridge import ROOT,REF,DXC,CROSS,UAM,run,sha

def scalar_push_words(text):
    """Keep the actual byte ABI: EOT's vec4 at byte 40 is not std140-aligned."""
    pattern=r'layout\(push_constant, scalar\) uniform \w+\n\{(.*?)\n\} (\w+);'
    m=re.search(pattern,text,re.S)
    if not m:return text
    fields=[];size=0
    for line in m[1].strip().splitlines():
        f=re.fullmatch(r'\s*layout\(offset = (\d+)\) (uint|int|float|[iu]?vec[234]) (\w+);',line)
        if not f:raise ValueError('unhandled scalar push member '+line)
        offset=int(f[1]);typ=f[2];n=int(typ[-1]) if typ.startswith(('vec','uvec','ivec')) else 1
        if offset%4:raise ValueError('unaligned scalar push member')
        words=[f'eotHostPush.v[{(offset+4*i)//16}].'+ 'xyzw'[((offset+4*i)%16)//4] for i in range(n)]
        expr=words[0] if n==1 else f'uvec{n}('+','.join(words)+')'
        if typ=='float' or typ.startswith('vec'):expr='uintBitsToFloat('+expr+')'
        elif typ=='int' or typ.startswith('ivec'):expr=typ+'('+expr+')'
        fields.append((m[2]+'.'+f[3],expr));size=max(size,offset+4*n)
    block=f'// eot-host-push bytes={size} binding=5 (original scalar offsets)\nlayout(binding = 5, std140) uniform EotHostPush {{ uvec4 v[{(size+15)//16}]; }} eotHostPush;'
    text=text[:m.start()]+block+text[m.end():]
    for name,expr in fields:text=re.sub(r'\b'+re.escape(name)+r'\b','('+expr+')',text)
    return text

def main():
    source=ROOT/'sources/EdgeOfTimeRecomp/src/gpu/shaders/hlsl'
    output=ROOT/'out/deko-host-shaders';output.mkdir(parents=True,exist_ok=True)
    for p in source.glob('*'): (output/p.name).write_bytes(p.read_bytes())
    blit=output/'blit_ps.hlsl';text=blit.read_text(encoding='utf-8')
    # BoxDownsample's taps is min(ratio,8), and this mode clamps ratio to >=2.
    # UAM approximates a dynamic uint divide with floats. Select exact constant
    # divisions over the complete bounded denominator domain instead.
    helper='uint EotDkDivideTaps(uint n,uint d) {\n'+''.join(
        f'    if (d == {d}u) return n / {d}u;\n' for d in range(1,9))+'    return 0u;\n}\n\n'
    anchor='float4 BoxDownsample('
    if text.count(anchor)!=1:raise ValueError('blit downsample changed')
    text=text.replace(anchor,helper+anchor)
    for axis in ['x','y']:
        old=f'({axis} * ratio + ratio / 2u) / taps'
        if text.count(old)!=1:raise ValueError('blit tap division changed')
        text=text.replace(old,f'EotDkDivideTaps({axis} * ratio + ratio / 2u, taps)')
    blit.write_text(text,encoding='utf-8',newline='\n')
    taa=output/'taa_ps.hlsl';text=taa.read_text(encoding='utf-8')
    block=re.search(r'#ifdef __spirv__\n.*?\n#else\n(.*?)\n#endif',text,re.S)
    if not block: raise ValueError('TAA ABI changed')
    body=block[1].replace('ConstantBuffer<TaaConstants> g_Taa : register(b0, space4);',
        '[[vk::binding(0,8)]] ConstantBuffer<TaaConstants> g_Taa;')
    text=text[:block.start()]+body+text[block.end():]
    if 'RawBufferLoad' in text or 'uint64_t' in text:raise ValueError('TAA address remains')
    taa.write_text(text,encoding='utf-8',newline='\n')
    spec=importlib.util.spec_from_file_location('deko3d_glsl',REF/'tools/deko3d_glsl.py')
    converter=importlib.util.module_from_spec(spec);spec.loader.exec_module(converter)
    records={};failures={}
    # The three derive_depth_stencil helpers are D3D12-only, not part of EOT's
    # current Vulkan host library. They are not silently substituted here.
    for p in sorted(output.glob('*.hlsl')):
        if p.stem.startswith('derive_depth_stencil_'):continue
        stage='vert' if p.stem.endswith('_vs') else 'frag';spv=p.with_suffix('.spv');vk=p.with_suffix('.vk.glsl');glsl=p.with_suffix('.glsl');dksh=p.with_suffix('.dksh')
        try:
            run([DXC,'-spirv','-T','vs_6_0' if stage=='vert' else 'ps_6_0','-HV','2021',
                 '-fvk-use-dx-layout','-all-resources-bound','-I',output,'-Fo',spv,p])
            run([CROSS,spv,'--version','460','--vulkan-semantics','--relax-nan-checks','--output',vk])
            text,notes=converter.convert(scalar_push_words(vk.read_text(encoding='utf-8')),stage,{5:0,6:1,7:2,8:4},'ids')
            text=text.replace('return v[i];','return i == 0u ? v.x : i == 1u ? v.y : i == 2u ? v.z : v.w;')
            glsl.write_text(text,encoding='utf-8',newline='\n')
            log=run([UAM,'-s',stage,'-o',dksh,glsl])
            if log.strip():raise ValueError('UAM diagnostic: '+log)
            records[p.stem]={'stage':stage,'dksh_sha256':sha(dksh),'bytes':dksh.stat().st_size,'log':log,'notes':notes}
        except Exception as e:failures[p.stem]=str(e)[-4000:]
    report={'compiled':len(records),'failed':len(failures),'shaders':records,'failures':failures,
            'console_execution':False,'taa_ubo_slot':4,'taa_txq_slot_conflict':False}
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2));raise SystemExit(bool(failures))
if __name__=='__main__':main()
