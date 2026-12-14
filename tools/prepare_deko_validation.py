"""Private real-shader input for the separate Switch deko3d validation NRO."""
from pathlib import Path
import importlib.util,json,re,struct
from eot_deko_shader_bridge import ROOT,REF,UAM,DXC,run,sha

def txq_stats(data):
    _,_,control,code,programs,_=struct.unpack_from('<6I',data)
    _,entry,gprs,cb_off,cb_size,scratch=struct.unpack_from('<6I',data,programs)
    start=control+entry+0x50;end=control+(cb_off if cb_size else code)
    txq=0
    for group in range(start,end-31,32):
        for i in (1,2,3):
            hi=struct.unpack_from('<I',data,group+i*8+4)[0]
            txq+= (hi&0xfff80000) in (0xdf480000,0xdf500000)
    return {'txq':txq,'gprs':gprs,'scratch':scratch}

def main():
    folder=ROOT/'out/deko-validation-input';folder.mkdir(parents=True,exist_ok=True)
    header=['// Private game-derived shaders. Generated; never publish.\n#pragma once\n']
    records=[]
    vertex='''#version 460
// banjo-dk ubo=0x0 ssbo=0x0 tex=0
layout(location = 0) out vec4 uv;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    uv = vec4(p, 0.5, 1.0);
    gl_Position = vec4(p * vec2(2.0, -2.0) + vec2(-1.0, 1.0), 0.0, 1.0);
}
'''
    shaders=[('fullscreen',0,vertex)]
    for name in ['d1584ed0c3f38693','940c3fcb63aa3569']:
        text=(ROOT/f'out/deko-smoke/{name}/{name}.glsl').read_text(encoding='utf-8')
        shaders.append((name,4,text))
    spec=importlib.util.spec_from_file_location('eot_txq',REF/'tools/deko3d_glsl_opt.py')
    opt=importlib.util.module_from_spec(spec);spec.loader.exec_module(opt)
    originals=list(shaders[1:])
    for mode in (1,2):
        for name,stage,source in originals:
            text=opt.pass_txq(source)
            if 'g_banjoTxq' not in text:raise ValueError('no TXQ candidate '+name)
            if mode==2:
                text=text.replace('ssbo=0x0','ssbo=0x4000',1)
                text=text.replace('void main()', 'layout(binding = 14, std430) buffer EotTxqVerify { uint mismatch; } eotTxqVerify;\n\nvoid main()',1)
                old='out_var_SV_Target0 = vec4(1.0, 0.0, 1.0, 1.0);'
                if text.count(old)!=1:raise ValueError('no GPU verify output')
                text=text.replace(old,old+'\n        atomicOr(eotTxqVerify.mismatch, 1u);')
            text=text.replace('\n',f'\n#define SPIRV_CROSS_CONSTANT_ID_908 {mode}u\n',1)
            shaders.append((name+('_table' if mode==1 else '_verify'),stage,text))
    for i,(name,stage,text) in enumerate(shaders):
        glsl=folder/(name+'.glsl');dksh=folder/(name+'.dksh')
        glsl.write_text(text,encoding='utf-8',newline='\n')
        run([UAM,'-s','vert' if stage==0 else 'frag','-o',dksh,glsl])
        # Deliberately omit embedded DKSH from the BDK3 blob: the console must
        # compile this exact source, and the callback compares it to the host.
        blob=struct.pack('<4I',0x334b4442,stage,len(text.encode()),0)+text.encode()
        if i==0:
            hlsl=folder/'fullscreen.hlsl';spv=folder/'fullscreen.spv'
            hlsl.write_text('void main(uint id:SV_VertexID,out float4 pos:SV_Position,out float4 uv:TEXCOORD0) { float2 p=float2((id<<1)&2,id&2); uv=float4(p,.5,1); pos=float4(p*float2(2,-2)+float2(-1,1),0,1); }\n',encoding='utf-8')
            run([DXC,'-spirv','-T','vs_6_0','-E','main','-fvk-invert-y','-Fo',spv,hlsl])
        else:
            base=name.split('_')[0];spv=ROOT/f'out/deko-smoke/{base}/{base}.spv'
        for suffix,data in [('blob',blob),('expected',dksh.read_bytes()),('spv',spv.read_bytes())]:
            header.append(f'alignas(16) static const unsigned char shader_{i}_{suffix}[]={{\n'+
                ','.join(str(b) for b in data)+'\n};\n')
        stats=txq_stats(dksh.read_bytes())
        if name.endswith('_table') and stats['txq']!=0:raise ValueError('TXQ remained in compiled table variant')
        if name in ('d1584ed0c3f38693','940c3fcb63aa3569') and not stats['txq']:raise ValueError('baseline has no TXQ')
        records.append({'name':name,'stage':stage,'source_sha256':sha(glsl),'dksh_sha256':sha(dksh),'maxwell':stats})
    header.append('struct ValidationShader { const char* name; const unsigned char* blob; unsigned size; const unsigned char* expected; unsigned expectedSize; const unsigned char* spv; unsigned spvSize; };\n')
    header.append('static const ValidationShader validationShaders[]={\n'+',\n'.join(
        f'{{"{name}",shader_{i}_blob,sizeof(shader_{i}_blob),shader_{i}_expected,sizeof(shader_{i}_expected),shader_{i}_spv,sizeof(shader_{i}_spv)}}'
        for i,(name,_,_) in enumerate(shaders))+'\n};\n')
    (folder/'validation_shaders.h').write_text(''.join(header),encoding='utf-8',newline='\n')
    (folder/'inputs.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
