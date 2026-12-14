"""Validate actual SPIR-V rewrite, format eligibility and exact linked consumers."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,tomllib
from check_uniform_shader_cache import load_split,PAIRS
from prepare_shader_uniforms import PIXEL_HOT
from check_native_zcull import method,elf_range
from prepare_native_stutter import restore_boot_precompile
from prepare_native_pixel import adapt_shader,adapt_pipeline_pixel,restore_pipeline_pixel
from prepare_native_postprocess import restore_draw_postprocess,adapt_pipeline_postprocess,restore_pipeline_postprocess
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');ap.add_argument('--reuse-shader-proof',action='store_true');a=ap.parse_args()
 d=ROOT/f'out/reports/native-pixel-{VERSION}';d.mkdir(exist_ok=True,parents=True)
 clang='C:/Program Files/LLVM/bin/clang++.exe';plume=ROOT/'sources/EdgeOfTimeRecomp/thirdparty/plume';smol=ROOT/'sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/smol-v/source'
 include=['-I'+str(p) for p in (ROOT/'native',plume,smol)]
 exe=d/'pixel-test.exe'
 subprocess.run([clang,'-std=c++23','-O2','-DNOMINMAX',*include,str(ROOT/'tools/native_pixel_test.cpp'),str(ROOT/'native/pixel_specialization.cpp'),'-o',str(exe)],check=True)
 sample=ROOT/'out/reports/native-uniforms-0.4.15/bdf5858ac248e242-3.spv'
 output=subprocess.check_output([str(exe),str(sample)],text=True);print(output.strip(),flush=True);(d/'host-result.txt').write_text(output,encoding='utf-8')
 cases=int(re.search(r'PASS: (\d+)',output)[1])
 fingerprint={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'native/pixel_specialization.cpp',ROOT/'native/pixel_specialization.h',ROOT/'tools/native_pixel_cache_test.cpp',ROOT/'tools/native_pixel_test.cpp',ROOT/'tools/check_native_pixel.py',ROOT/'out/spirv-tools-host/source/opt/SPIRV-Tools-opt.lib',ROOT/'out/spirv-tools-host/source/SPIRV-Tools.lib',ROOT/'out/native/shader_spirv.zst',ROOT/'out/native/shader_cache_switch.cpp')}
 proof=d/'shader-validation.json'
 cached=json.loads(proof.read_text(encoding='utf-8')) if proof.exists() else {}
 if a.reuse_shader_proof or cached.get('inputs')==fingerprint:
  shader=cached;assert shader['inputs']==fingerprint
  assert sha(d/'modules.csv')==shader['modules_csv_sha256']
 else:
  cache=d/'cache';cache.mkdir(exist_ok=True)
  entries,blob,_=load_split(ROOT/'out/native');packed=cache/'all.smolv';packed.write_bytes(blob)
  hot=set(PIXEL_HOT)
  main_log=(ROOT/'out/reports/native-boot-0.4.16/switch-lite-028/eot_native_boot_028.log').read_text(encoding='utf-8')
  hot.update(re.findall(r'\[nx_main_shader\].*? ps=([0-9a-f]{16})',main_log))
  census=json.loads((ROOT/'out/reports/native-026-analysis.json').read_text(encoding='utf-8'));hot.update(h for h,count in census['pixel_top8_subset'])
  slots=cache/'slots.txt';slots.write_text(''.join(f'{h:016x} {off} {e[off]} {e[size]} {int(f"{h:016x}" in hot)}\n' for h,e in entries.items() for off,size in PAIRS if e[size]),encoding='utf-8')
  batch=d/'pixel-cache-test.exe'
  subprocess.run([clang,'-std=c++23','-O2','-DNOMINMAX','-fms-runtime-lib=dll',*include,'-I'+str(ROOT/'sources/rexglue-sdk/thirdparty/spirv-tools/include'),str(ROOT/'tools/native_pixel_cache_test.cpp'),str(ROOT/'native/pixel_specialization.cpp'),str(smol/'smolv.cpp'),str(ROOT/'out/spirv-tools-host/source/opt/SPIRV-Tools-opt.lib'),str(ROOT/'out/spirv-tools-host/source/SPIRV-Tools.lib'),'-o',str(batch)],check=True)
  counts=json.loads(subprocess.check_output([str(batch),str(packed),str(slots),str(d)],text=True));assert counts['modules']==34981
  print('Entire cache validated: '+json.dumps(counts),flush=True)
  assert counts['disabled_byte_identical_paths']==counts['enabled_independent_reference_identical_paths']==counts['folded_hot_variants']*2
  assert counts['structurally_proven_variants']==counts['patched'] and counts['folded_hot_variants']>=50
  shader={'inputs':fingerprint,'counts':counts,'modules_csv_sha256':sha(d/'modules.csv'),'Vulkan_1_2':'PASS',
   'disabled_paths_byte_identical':True,'enabled_paths_independent_zero_flag_reference_byte_identical':True,
   'SPIRV_Tools_libraries':{str(q.relative_to(ROOT)):sha(q) for q in (ROOT/'out/spirv-tools-host/source/opt/SPIRV-Tools-opt.lib',ROOT/'out/spirv-tools-host/source/SPIRV-Tools.lib')},
   'scope':'all 34981 variants decoded; every changed module Vulkan validated and all other instructions byte-identical; both BDA/UBO paths independently folded for observed/UBO hot shaders; device rendering/performance unverified'}
  proof.write_text(json.dumps(shader,indent=2)+'\n',encoding='utf-8')
 if a.host_only:return
 g=ROOT/'out/boot-switch/native-switch';original=(ROOT/'sources/EdgeOfTimeRecomp/src/gpu/shaders/guest_shaders.cpp').read_text(encoding='utf-8')
 actual=(g/'guest_shaders.cpp').read_text(encoding='utf-8');assert actual==adapt_shader(original)
 before=ROOT/'out/reports/native-boot-0.4.17/source_snapshot/out/boot-switch/native-switch/pipeline_cache.cpp'
 pipeline=(g/'pipeline_cache.cpp').read_text(encoding='utf-8');assert restore_boot_precompile(restore_pipeline_pixel(restore_pipeline_postprocess(pipeline)))==before.read_text(encoding='utf-8')
 assert adapt_pipeline_postprocess(adapt_pipeline_pixel(before.read_text(encoding='utf-8')))==restore_boot_precompile(pipeline)
 # Format mapping and actual shared-constant producer remain identical. These
 # four target mappings add no high bits; layout high bits are separately gated.
 source=ROOT/'sources/EdgeOfTimeRecomp/src/gpu/format.cpp'
 assert sha(source)==sha(ROOT/'out/reports/native-boot-0.4.17/source_snapshot'/source.relative_to(ROOT))
 draw=ROOT/'out/boot-switch/native-switch/draw.cpp'
 assert restore_draw_postprocess(draw.read_text(encoding='utf-8'))==(ROOT/'out/reports/native-boot-0.4.17/source_snapshot'/draw.relative_to(ROOT)).read_text(encoding='utf-8')
 for p in (ROOT/'native').glob('*.toml'):
  assert tomllib.loads(p.read_text(encoding='utf-8'))['eot_switch_pixel_specialization']==('pixel_experimental' in p.name)
 base=tomllib.loads((ROOT/'native/eot_native_boot_720p_stock.toml').read_text(encoding='utf-8'));off=tomllib.loads((ROOT/'native/eot_native_boot_pixel_experimental.toml').read_text(encoding='utf-8'))
 assert {k for k in base.keys()|off.keys() if base.get(k)!=off.get(k)}=={'eot_switch_pixel_specialization'}
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';ed=elf.read_bytes();nd=nro.read_bytes()
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';obj=nm.replace('-nm.exe','-objdump.exe');syms=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True)
 linked=[]
 for i,prefix in enumerate(('eot::nx::SpecializePixelOutput(','eot::nx::PixelOutputConstant(','eot::gpu::GetHostShaderByHash(','eot::gpu::GetOrCreatePipeline(','eot::nx::PrepareGuestShader(')):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [TtWw] ('+re.escape(prefix)+r'[^\n]*)$',syms);assert m,prefix
  address,size=int(m[1],16),int(m[2],16);code=elf_range(ed,address,size);assert nd[address:address+size]==code
  asm=subprocess.check_output([obj,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True);(d/f'method-{i}.asm').write_text(asm,encoding='utf-8')
  if i==2:assert 'PrepareGuestShader(' in asm and 'PixelSpecializationEnabled(' in asm
  if i==3:assert 'PixelOutputConstant(' in asm and 'PixelSpecializationEnabled(' in asm
  linked.append({'name':m[3],'address':hex(address),'code_sha256':hashlib.sha256(code).hexdigest()})
 assert b'[nx_pixel]' in nd and b'eot_switch_pixel_specialization' in nd
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':cases,'shader_validation':shader,
  'linked_methods':linked,'guest_PSO_key_and_CSV_ABI_unchanged':True,'original_float_scene_scaling_unchanged':True,'same_NRO_reference_profile':True,
  'no_extra_runtime_shader_variants':True,'disabled_modules_are_original_bytes':True,'specialization_default_enabled':False,'hardware_GPU_speedup':'unverified'}
 (ROOT/'out/reports/native-pixel-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: all shader variants and exact NRO pixel specialization consumers; hardware FPS unverified',flush=True)
if __name__=='__main__':main()
