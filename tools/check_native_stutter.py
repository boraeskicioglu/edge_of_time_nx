"""Verify actual pipeline lifecycle/recovery/warmup paths and final ELF/NRO consumers."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,subprocess,tomllib
from check_native_zcull import method,elf_range
from prepare_native_stutter import PINS,UPSTREAM,adapt_present,adapt_plume,adapt_pipeline,adapt_records,restore_boot_precompile
from prepare_native_libraries import restore_libraries
from prepare_native_pixel import restore_pipeline_pixel
from prepare_native_postprocess import restore_pipeline_postprocess
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args()
 d=ROOT/f'out/reports/native-stutter-{VERSION}';d.mkdir(parents=True,exist_ok=True);g=ROOT/'out/boot-switch/native-switch'
 adapter=json.loads((g/'stutter-adapter.json').read_text());prior=ROOT/'out/reports/native-boot-0.4.11/source_snapshot/out/boot-switch/native-switch'
 for name,pin in PINS.items():
  p=prior/name;assert sha(p)==pin
  actual=(adapt_present if name=='present.cpp' else adapt_plume)(p.read_text(encoding='utf-8'));assert (g/name).read_text(encoding='utf-8')==actual
 for name,pin in UPSTREAM.items():
  p=ROOT/'sources/EdgeOfTimeRecomp/src/gpu/pipeline'/name;original=p.read_text(encoding='utf-8');assert hashlib.sha256(original.encode()).hexdigest()==pin
  actual=(adapt_pipeline if name=='pipeline_cache.cpp' else adapt_records)(original);assert (g/name).read_text(encoding='utf-8')==actual
 for n,h in adapter['output_sha256'].items():assert sha(g/n)==h
 for n,h in adapter['cache_key_inputs'].items():assert sha(ROOT/n)==h
 key=hashlib.sha256(json.dumps({'files':adapter['cache_key_inputs'],'plume':adapter['output_sha256']['plume_vulkan.cpp'],'format':1},sort_keys=True).encode()).hexdigest()
 legacy_path=ROOT/'out/reports/native-boot-0.4.12/source_snapshot/out/boot-switch/native-switch/stutter-adapter.json';legacy=json.loads(legacy_path.read_text(encoding='utf-8'));assert sha(legacy_path)==adapter['legacy_receipt_sha256']
 excluded={'native/pipeline_cache.cpp','native/pipeline_cache_file.h','native/cache_publish.h'}
 abi=lambda values:{n.replace(chr(92),'/'):h for n,h in values.items() if n.replace(chr(92),'/') not in excluded}
 compatible=abi(adapter['cache_key_inputs'])==abi(legacy['cache_key_inputs']) and adapter['output_sha256']['plume_vulkan.cpp']==legacy['output_sha256']['plume_vulkan.cpp']
 assert compatible==adapter['legacy_0_4_12_key_reused']
 if compatible:key=legacy['cache_key']
 assert key==adapter['cache_key'] and key in (g/'pipeline_cache_id.h').read_text()
 # Independently check that a changed SPIR-V blob gets a fresh binary key,
 # while the old guest-hash journal remains readable with the identical ABI.
 excluded_journal=excluded|{'out/native/shader_spirv.zst','out/native/shader_cache_switch.cpp','native/shader_uniforms.cpp','native/graphics_libraries.cpp','native/graphics_libraries.h','native/pixel_specialization.cpp','native/pixel_specialization.h','native/postprocess_specialization.h','out/boot-switch/native-switch/guest_shaders.cpp'}
 def journal_abi(values):
  result={n.replace(chr(92),'/'):h for n,h in values.items() if n.replace(chr(92),'/') not in excluded_journal}
  if values is adapter['cache_key_inputs']:result['out/boot-switch/native-switch/pipeline_cache.cpp']=hashlib.sha256(restore_boot_precompile(restore_pipeline_pixel(restore_pipeline_postprocess((g/'pipeline_cache.cpp').read_text(encoding='utf-8')))).encode()).hexdigest()
  return result
 same_binder=(ROOT/'native/shader_uniforms.cpp').read_text(encoding='utf-8').replace('vertices=17 pixels=14','vertices=10 pixels=10')==(ROOT/'out/reports/native-boot-0.4.14/source_snapshot/native/shader_uniforms.cpp').read_text(encoding='utf-8')
 base_hash=hashlib.sha256(restore_libraries((g/'plume_vulkan.cpp').read_text(encoding='utf-8')).encode()).hexdigest()
 assert base_hash==adapter['pre_library_plume_sha256']
 journal_compatible=journal_abi(adapter['cache_key_inputs'])==journal_abi(legacy['cache_key_inputs']) and base_hash==legacy['output_sha256']['plume_vulkan.cpp'] and same_binder
 assert journal_compatible==adapter['observed_journal_layout_compatible']
 assert adapter['observed_journal_key']==(legacy['cache_key'] if journal_compatible else key)
 assert not compatible and journal_compatible and key!=adapter['observed_journal_key']
 assert adapter['observed_journal_key'] in (g/'pipeline_cache_id.h').read_text()
 # Actual compiled helper and actual source selection block, with only external boundaries mocked.
 s=(ROOT/'native/pipeline_cache.cpp').read_text();s=re.sub(r'^#include[^\n]*\n','',s,flags=re.M);s=re.sub(r'REXCVAR_DEFINE_BOOL.*?\.lifecycle\(.*?\);','',s,flags=re.S);(d/'actual-pipeline-manager.inc').write_text(s)
 present=(g/'present.cpp').read_text();m=method(present,'void PresentCapturedLocked(');start=m.index('  GuestTexture *front = nullptr;');stop=m.index('  s.swap_chain->setVsyncEnabled',start)
 (d/'actual-present-choice.inc').write_text('GuestTexture* ChoosePresent(VideoState& s,u32 front_buffer_texture_va,const u32(&front_fetch)[6]) {\n'+m[start:stop]+'return front;\n}\n')
 pipeline=(g/'pipeline_cache.cpp').read_text();records=(g/'pso_records.cpp').read_text();warm=method(pipeline,'void PsoCachePrecache(');(d/'actual-prewarm.inc').write_text(warm)
 (d/'actual-precompile.inc').write_text(method(pipeline,'PsoBuildResult BuildPipelineFromRecord('))
 build_method=method(pipeline,'plume::RenderPipeline *GetOrCreatePipeline(');aa=build_method.index('  if (!pso) {');bb=build_method.index('  auto it = c.map.find(key);',aa);(d/'actual-failed-precompile.inc').write_text(build_method[aa:bb])
 assert 'PsoPrecacheStart' not in warm and 'CompiledInPipelines' not in warm and 'LoadPsoCsvDir' not in warm
 assert 'rows<4096' in warm and 'bytes<=8*1024*1024' in warm
 assert 'entry.used=true' not in warm
 assert 'if (!worker) c.map.emplace(key, Entry{nullptr' in method(pipeline,'plume::RenderPipeline *GetOrCreatePipeline(')
 assert 'c.capture && !it->second.recorded' in pipeline
 for f in ('PsoCsvHeader(','PsoRecordToCsv(','PsoCsvParseHeader(','PsoRecordFromCsv('):
  # Parser/schema serialization are unchanged; no raw pipeline or guest pointers in the journal.
  assert method(records, next(line.strip() for line in records.splitlines() if f in line and line.endswith('{')))==method((ROOT/'sources/EdgeOfTimeRecomp/src/gpu/pipeline/pso_records.cpp').read_text(),next(line.strip() for line in records.splitlines() if f in line and line.endswith('{')))
 flush=method(records,'void PsoCaptureFlush(');assert 'fopen' not in flush and 'QueuePipelineRecords' in flush
 main_cpp=(ROOT/'native/main.cpp').read_text();assert main_cpp.index('eot::gpu::PsoCachePrecache();')>main_cpp.index('Video::CreateHostDevice(') and main_cpp.index('eot::gpu::PsoCachePrecache();')<main_cpp.index('entering real recompiled guest')
 outputs={};cases={};clang='C:/Program Files/LLVM/bin/clang++.exe'
 for name in ('native_stutter_test.cpp','native_prewarm_test.cpp','native_precompile_spec_test.cpp'):
  p=d/name;shutil.copy2(ROOT/'tools'/name,p);exe=p.with_suffix('.exe')
  subprocess.run([clang,'-std=c++23','-O2','-D_CRT_SECURE_NO_WARNINGS',*[ '-I'+str(q) for q in (ROOT/'native',ROOT/'sources/volk-switch',ROOT/'out/mesa/sdk/include',g,d)],str(p),'-o',str(exe)],check=True)
  sandbox=d/('host-run' if 'stutter' in name else 'warm-run');assert sandbox.resolve().is_relative_to(d.resolve());out=subprocess.check_output([str(exe),str(sandbox)],text=True)
  cases[name]=int(re.search(r'PASS: (\d+)',out)[1]);outputs[name]=out;(d/(name+'.txt')).write_text(out);print(out.strip(),flush=True)
 if a.host_only:return
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';nd=nro.read_bytes();data=elf.read_bytes()
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';objdump=nm.replace('-nm.exe','-objdump.exe');syms=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,prefix in enumerate(['eot::nx::PipelineCacheFor(','eot::nx::PipelineCacheBuilt(','eot::nx::ShutdownPipelineCache(','eot::nx::QueuePipelineRecords(','eot::gpu::PsoCachePrecache(','eot::gpu::BuildPipelineFromRecord(','eot::gpu::PsoCaptureFlush(','eot::gpu::PresentCapturedLocked(','plume::VulkanGraphicsPipeline::VulkanGraphicsPipeline(','plume::VulkanDevice::release(']):
  matches=list(re.finditer(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [Tt] ('+re.escape(prefix)+r'[^\n]*)$',syms));assert matches,prefix
  m=matches[0];address,size=int(m[1],16),int(m[2],16);code=elf_range(data,address,size);assert nd[address:address+size]==code
  asm=subprocess.check_output([objdump,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True);(d/f'method-{i}.asm').write_text(asm)
  if i==6:assert 'QueuePipelineRecords(' in asm and '<fopen>' not in asm
  if i==8:assert 'PipelineCacheFor(' in asm and 'PipelineCacheBuilt(' in asm
  if i==9:
   release=method((g/'plume_vulkan.cpp').read_text(),'void VulkanDevice::release(')
   assert release.index('ShutdownPipelineCache(')<release.index('vkDestroyDevice(')
   assert 'ShutdownPipelineCache(' in asm
   # Volk calls are indirect. Resolve the loaded function-pointer address from
   # actual ADRP/LDR operands rather than guessing the nearest objdump label.
   ptr=int(re.search(r'(?m)^([0-9a-f]+) [0-9a-f]+ [Bb] volk::vkDestroyDevice$',syms)[1],16)
   tail=asm[asm.index('ShutdownPipelineCache('):];found=False
   for page in re.finditer(r'adrp\s+x(\d+), ([0-9a-f]+)',tail):
    reg=page[1];load=re.search(r'ldr\s+x'+reg+r', \[x'+reg+r', #(\d+)\]',tail[page.end():])
    if load and int(page[2],16)+int(load[1])==ptr:
     assert re.search(r'blr\s+x'+reg,tail[page.end()+load.end():]);found=True
   assert found,'device destruction function pointer not resolved after worker shutdown'
  linked.append({'name':m[3],'address':hex(address),'code_sha256':hashlib.sha256(code).hexdigest()})
 for flag in ('pipeline_cache','prewarm','present_recovery'):
  for p in (ROOT/'native').glob('*.toml'):assert tomllib.loads(p.read_text())['eot_switch_'+flag] is True
 for marker in (b'[nx_present] recovered',b'[nx_stutter]',b'[nx_hitch]',b'[nx_prewarm]',b'[nx_pipeline_cache]'):assert marker in nd
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':cases,'policy':adapter,'linked_methods':linked,'shader_cache_changed_for_Native026':True,'hardware_freeze_reduction':'unverified','hardware_black_frame_recovery':'unverified','known_remaining_limit':'new pipelines on first use and sustained GPU scene cost; no 30 FPS claim','test_scope':'actual helper + source blocks, mocked Vulkan/CSV boundaries; no Switch GPU emulation'}
 (ROOT/'out/reports/native-stutter-regression.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS: exact linked NRO consumers and checked cache/recovery composition',flush=True)
if __name__=='__main__':main()
