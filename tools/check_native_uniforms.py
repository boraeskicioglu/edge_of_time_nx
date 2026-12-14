"""Validate actual UBO lifetime/binding code and the exact linked NRO."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,subprocess,tomllib
from check_native_zcull import method,elf_range
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args()
 dest=ROOT/f'out/reports/native-uniforms-{VERSION}';dest.mkdir(exist_ok=True)
 src=(ROOT/'native/shader_uniforms.cpp').read_text(encoding='utf-8')
 actual=re.sub(r'^#include[^\n]*\n','',src,flags=re.M)
 actual=re.sub(r'REXCVAR_DEFINE_BOOL.*?\.lifecycle\(.*?\);','',actual,flags=re.S)
 (dest/'actual-uniforms.inc').write_text(actual,encoding='utf-8')
 test=dest/'native_uniform_test.cpp';shutil.copy2(ROOT/'tools/native_uniform_test.cpp',test)
 exe=dest/'uniform-test.exe'
 subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-I'+str(ROOT/'out/mesa/sdk/include'),'-I'+str(ROOT/'native'),str(test),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe)],text=True);print(output.strip());assert 'PASS:' in output
 (dest/'host-result.txt').write_text(output,encoding='utf-8')
 draw=(ROOT/'out/boot-switch/native-switch/draw.cpp').read_text(encoding='utf-8')
 cache=draw[draw.index('struct ConstFileCache {'):draw.index('bool UploadFloatFile(')]
 code=cache+method(draw,'bool UploadFloatFile(')+'\n'+method(draw,'bool UploadZeroBuffer(')
 (dest/'actual-uniform-uploads.inc').write_text(code,encoding='utf-8')
 test=dest/'native_uniform_upload_test.cpp';shutil.copy2(ROOT/'tools/native_uniform_upload_test.cpp',test)
 exe=dest/'upload-test.exe';subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2',str(test),'-o',str(exe)],check=True)
 upload_output=subprocess.check_output([str(exe)],text=True);print(upload_output.strip())
 (dest/'upload-result.txt').write_text(upload_output,encoding='utf-8')
 if a.host_only:return
 build=ROOT/'out/boot-switch';gen=build/'native-switch'
 adapter=json.loads((gen/'uniform-adapter.json').read_text(encoding='utf-8'))
 for name,digest in adapter['output_sha256'].items():assert sha(gen/name)==digest,name
 draw=(gen/'draw.cpp').read_text(encoding='utf-8');ring=(gen/'frame_ring.cpp').read_text(encoding='utf-8');device=(gen/'device.cpp').read_text(encoding='utf-8')
 replay=method(draw,'void ReplayDraw(')
 assert replay.index('spec |= eot::nx::kShaderUniformSpec')<replay.index('ResolveHostShader(')
 assert 'uniform_constants ? 224u : (ps ? ps->floatConstantRegs : 16u)' in draw
 assert '0, uniform_constants ? 256u : vs->floatConstantRegs,' in draw
 assert 'uniform_constants ? 256u : std::clamp(vs->floatConstantRegs' in draw
 assert 'ShaderUniformBind(s, pk.vs_consts, pk.ps_consts, shared_alloc)' in replay
 assert 'UploadAllocate(4096, kConstantBufferAlignment, out)' in method(draw,'bool UploadZeroBuffer(')
 retire=method(ring,'void AdvanceAndWaitReused(')
 assert retire.index('waitForCommandFence')<retire.index('ShaderUniformResetFrame')<retire.index('UploadRingResetFrame')
 shutdown=method(device,'void Video::Shutdown(');assert shutdown.index('waitForCommandFence')<shutdown.index('ShaderUniformShutdown')
 assert device.index('ShaderUniformInit(s)')<device.index('bool BuildHelperPipelines')
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';objdump=nm.replace('-nm.exe','-objdump.exe')
 elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';raw=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True)
 data=elf.read_bytes();nd=nro.read_bytes();linked=[]
 for i,name in enumerate(['ShaderUniformInit','ShaderUniformBind','ShaderUniformResetFrame','ShaderUniformBeginCommandList','ShaderUniformShutdown']):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) T (eot::nx::'+name+r'\([^\n]*)$',raw);assert m,name
  addr,size=int(m[1],16),int(m[2],16);code=elf_range(data,addr,size);assert nd[addr:addr+size]==code
  asm=subprocess.check_output([objdump,'-d','--demangle',f'--start-address={addr}',f'--stop-address={addr+size}',str(elf)],text=True)
  (dest/f'method-{i}.asm').write_text(asm,encoding='utf-8');linked.append({'name':m[3],'address':hex(addr),'code_sha256':hashlib.sha256(code).hexdigest()})
 base=tomllib.loads((ROOT/'native/eot_native_boot.toml').read_text(encoding='utf-8'));off=tomllib.loads((ROOT/'native/eot_native_boot_ubo_off.toml').read_text(encoding='utf-8'))
 assert {k for k in base.keys()|off.keys() if base.get(k)!=off.get(k)}=={'eot_switch_shader_ubo'}
 assert base['eot_switch_shader_ubo'] is True and off['eot_switch_shader_ubo'] is False
 for marker in (b'[nx_shader_ubo] enabled=',b'eot_switch_shader_ubo = true'):assert marker in nd
 shader=json.loads((ROOT/'out/reports/native-ubo-shader-validation.json').read_text(encoding='utf-8'))
 embedding=json.loads((ROOT/'out/reports/native-shader-embedding.json').read_text(encoding='utf-8'));assert shader['compressed_binary_sha256']==embedding['compressed_binary_sha256']
 assert shader['changed_vertex_shaders']==17 and shader['changed_pixel_shaders']==14 and shader['changed_variants']==93
 assert shader['previous_0_4_14_entries_and_variants_preserved']==14387 and b'vertices=17 pixels=14' in nd
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':int(re.search(r'PASS: (\d+)',output)[1]),
 'host_result':output.strip(),'upload_cases':int(re.search(r'PASS: (\d+)',upload_output)[1]),'upload_result':upload_output.strip(),'linked_methods':linked,'adapter':adapter,'shader_validation':shader,
 'same_NRO_ubo_off_profile':True,'hardware_speedup':'unverified'}
 (ROOT/'out/reports/native-uniforms-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: UBO shader cache and linked binder; same NRO control profile; hardware speedup unverified')
if __name__=='__main__':main()
