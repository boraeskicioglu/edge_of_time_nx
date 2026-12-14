"""Prove explicit shadow scaling, unchanged GPU paths and exact linked census consumers."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,subprocess,tomllib
from check_native_zcull import method,elf_range
from prepare_native_gpu_budget import adapt_settings,adapt_draw,SETTINGS_PIN,DRAW_PIN
from prepare_native_libraries import restore_libraries
from prepare_native_camera import restore_camera
from prepare_native_postprocess import restore_draw_postprocess
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args()
 g=ROOT/'out/boot-switch/native-switch';d=ROOT/f'out/reports/native-gpu-budget-{VERSION}';d.mkdir(parents=True,exist_ok=True)
 prior=ROOT/'out/reports/native-boot-0.4.13/source_snapshot'
 settings=ROOT/'sources/EdgeOfTimeRecomp/src/gpu/settings.h';assert hashlib.sha256(settings.read_text(encoding='utf-8').encode()).hexdigest()==SETTINGS_PIN
 draw=prior/'out/boot-switch/native-switch/draw.cpp';assert sha(draw)==DRAW_PIN
 assert (g/'gpu/settings.h').read_text(encoding='utf-8')==adapt_settings(settings.read_text(encoding='utf-8'))
 actual=restore_draw_postprocess((g/'draw.cpp').read_text(encoding='utf-8'));assert actual==adapt_draw(draw.read_text(encoding='utf-8'))
 for name in ('surfaces.cpp','resolve.cpp','textures.cpp','plume_vulkan.cpp','gpu_timing.cpp','present.cpp'):
  actual_source=(g/name).read_text(encoding='utf-8')
  if name=='plume_vulkan.cpp':actual_source=restore_libraries(actual_source)
  if name=='surfaces.cpp':actual_source=restore_camera(actual_source)
  assert actual_source==(prior/'out/boot-switch/native-switch'/name).read_text(encoding='utf-8'),name
 # Execute real source functions, not a second viewport/scaling implementation.
 adapted=(g/'gpu/settings.h').read_text(encoding='utf-8')
 functions=[method(adapted,'inline f32 ShadowMapTargetScale('),method(adapted,'inline i32 ScalePxBy('),method(adapted,'inline u32 ScaleDimBy('),method(actual,'ViewportInfo ComputeViewport('),method((g/'resolve.cpp').read_text(encoding='utf-8'),'bool MirrorAtScale('),method((g/'present.cpp').read_text(encoding='utf-8'),'void SelectPresentBlitMode(')]
 (d/'actual-gpu-budget.inc').write_text('\n\n'.join(functions),encoding='utf-8')
 p=d/'native_gpu_budget_test.cpp';shutil.copy2(ROOT/'tools'/p.name,p);exe=p.with_suffix('.exe')
 subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-I'+str(ROOT/'native'),str(p),'-o',str(exe)],check=True)
 result=subprocess.check_output([str(exe)],text=True);print(result.strip(),flush=True);(d/'host-result.txt').write_text(result,encoding='utf-8')
 base=tomllib.loads((ROOT/'native/eot_native_boot_540p.toml').read_text(encoding='utf-8'))
 profiles={}
 for name,diff in [('540p_fast',{'eot_shadow_map_size','eot_upscale'}),('540p_fast_shadow_reference',{'eot_upscale'}),('540p_fast_upscale_reference',{'eot_shadow_map_size'})]:
  p=ROOT/f'native/eot_native_boot_{name}.toml';v=tomllib.loads(p.read_text(encoding='utf-8'));assert {k for k in base.keys()|v.keys() if base.get(k)!=v.get(k)}==diff
  assert not v['eot_switch_gpu_categories'] and not v['eot_record'] and v['audio_mute'] is False
  profiles[name]=v
 assert profiles['540p_fast']['eot_shadow_map_size']==512 and profiles['540p_fast']['eot_upscale']=='bilinear'
 # Bicubic's real shader is five filtered samples; mode 0 is one, gamma and
 # color adjustment code unchanged. This is an explicit filtering tradeoff.
 blit=ROOT/'sources/EdgeOfTimeRecomp/src/gpu/shaders/hlsl/blit_ps.hlsl'
 assert sha(blit)=='0a954271a7ab1c8c3038e97499b761275bba0134fb4be99eeb4964c9776e6125'
 assert method(blit.read_text(encoding='utf-8'),'float4 CatmullRomUpsample(').count('tex.SampleLevel(')==5
 assert 's = tex.Sample(g_SamplerDescriptorHeap[one_to_one ? 1u : 0u], uv);' in method(blit.read_text(encoding='utf-8'),'float4 main(')
 if a.host_only:return
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';ed=elf.read_bytes();nd=nro.read_bytes()
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';objdump=nm.replace('-nm.exe','-objdump.exe');symbols=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,name in enumerate(['eot::nx::NoteMainSceneDraw(','eot::nx::ReportMainSceneDraws(','eot::gpu::(anonymous namespace)::ReplayDraw(','eot::nx::RendererPresented(']):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [Tt] ('+re.escape(name)+r'[^\n]*)$',symbols);assert m,name
  addr,size=int(m[1],16),int(m[2],16);code=elf_range(ed,addr,size);assert nd[addr:addr+size]==code
  asm=subprocess.check_output([objdump,'-d','--demangle',f'--start-address={addr}',f'--stop-address={addr+size}',str(elf)],text=True);(d/f'method-{i}.asm').write_text(asm,encoding='utf-8')
  if i==2:assert 'eot::nx::NoteMainSceneDraw(' in asm
  if i==3:assert 'eot::nx::ReportMainSceneDraws(' in asm
  linked.append({'name':m[3],'code_sha256':hashlib.sha256(code).hexdigest(),'address':hex(addr)})
 ninja=re.search(r'(?m)^CMAKE_MAKE_PROGRAM:FILEPATH=(.+)$',(build/'CMakeCache.txt').read_text())[1];deps={}
 for n in ['surfaces.cpp','resolve.cpp','draw.cpp','textures.cpp']:
  text=subprocess.check_output([ninja,'-C',str(build),'-t','deps',f'CMakeFiles/eot_native_core.dir/native-switch/{n}.obj'],text=True)
  headers=[l.strip().replace(chr(92),'/').lower() for l in text.splitlines() if l.strip().endswith('/gpu/settings.h') or l.strip().endswith('\\gpu\\settings.h')]
  assert headers==[(g/'gpu/settings.h').as_posix().lower()],headers
  assert (ROOT/'native/shadow_scale.h').as_posix().lower() in text.replace(chr(92),'/').lower();deps[n]=text
 (d/'compiled-dependencies.json').write_text(json.dumps(deps,indent=2)+'\n',encoding='utf-8')
 for n in [b'[nx_main_draws]',b'[nx_main_shader]']:assert n in nd
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':int(re.search(r'PASS: (\d+)',result)[1]),'host_result':result.strip(),'linked_methods':linked,'baseline_shadow_scaling_unchanged':True,'shadow_tile_512_atlas_1024':True,'original_viewport_and_resolve_executed_in_tests':True,'GPU_barriers_queries_copies_unchanged':True,'census_pairs':256,'profiles':profiles,'hardware_speedup':'unverified','image_quality':'explicit half-size shadow tiles and bilinear upscale only in fast profile'}
 (ROOT/'out/reports/native-gpu-budget-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: exact NRO GPU budget consumers, all compiled scale dependencies and controlled profiles',flush=True)
if __name__=='__main__':main()
