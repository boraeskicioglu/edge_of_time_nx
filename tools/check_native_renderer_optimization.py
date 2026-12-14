"""Verify actual barrier/FPS commands, full shader descriptor ABI and exact linked NRO."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,struct,subprocess,tempfile,zlib,tomllib
from check_native_zcull import method,elf_range
from check_uniform_shader_cache import load_split,PAIRS
from prepare_native_libraries import restore_libraries
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');args=ap.parse_args()
 dest=ROOT/f'out/reports/native-renderer-{VERSION}';dest.mkdir(exist_ok=True)
 gen=ROOT/'out/boot-switch/native-switch';cpp=(gen/'plume_vulkan.cpp').read_text(encoding='utf-8')
 code='\n\n'.join(method(cpp,x) for x in ['static VkPipelineStageFlags toStageFlags(','static VkImageLayout toImageLayout(','void VulkanCommandList::barriers('])
 (dest/'actual-renderer-barriers.inc').write_text(code,encoding='utf-8')
 fps=(ROOT/'native/fps_overlay.cpp').read_text(encoding='utf-8');fps=re.sub(r'^#include[^\n]*\n','',fps,flags=re.M);fps=re.sub(r'REXCVAR_DEFINE_BOOL.*?\.lifecycle\(.*?\);','',fps,flags=re.S)
 (dest/'actual-fps-overlay.inc').write_text(fps,encoding='utf-8')
 ring=(gen/'frame_ring.cpp').read_text(encoding='utf-8')
 (dest/'actual-descriptor-allocator.inc').write_text(method(ring,'u32 AllocateDescriptorSlot('),encoding='utf-8')
 header=(ROOT/'sources/EdgeOfTimeRecomp/src/gpu/resources.h').read_text(encoding='utf-8')
 null=re.search(r'kNullTextureDescriptorCount = (\d+),',header);assert null
 (dest/'descriptor-constants.inc').write_text('constexpr u32 kNullTextureDescriptorCount='+null[1]+';\n'+re.search(r'constexpr u32 kInvalidDescriptorIndex = [^;]+;',header)[0]+'\n',encoding='utf-8')
 outputs={};cases={};clang='C:/Program Files/LLVM/bin/clang++.exe'
 for name in ('native_renderer_barrier_test.cpp','native_fps_overlay_test.cpp','native_texture_heap_test.cpp'):
  path=dest/name;shutil.copy2(ROOT/'tools'/name,path);exe=path.with_suffix('.exe')
  command=[clang,'-std=c++23','-O2','-I'+str(ROOT/'native'),'-I'+str(ROOT/'sources/EdgeOfTimeRecomp/thirdparty/plume'),'-I'+str(ROOT/'out/mesa/sdk/include'),str(path),'-o',str(exe)]
  subprocess.run(command,check=True);output=subprocess.check_output([str(exe)],text=True);assert 'PASS:' in output
  key='barriers' if 'barrier' in name else 'FPS' if 'fps' in name else 'heap';cases[key]=int(re.search(r'PASS: (\d+)',output)[1]);outputs[key]=output
  (dest/(key+'-result.txt')).write_text(output,encoding='utf-8');print(re.search(r'PASS:.*',output)[0],flush=True)
 hud=json.loads(re.search(r'HUD_JSON_BEGIN\n(.*?)\nHUD_JSON_END',outputs['FPS'],re.S)[1]);(dest/'hud-rects.json').write_text(json.dumps(hud,indent=2)+'\n',encoding='utf-8')
 # Render the exact native clear rectangles, without fonts or generated images.
 width,height=224,64;pixels=[[(36,46,56) for x in range(width)] for y in range(height)]
 for event in hud['events']:
  color=(255,255,255) if event['white'] else (0,0,0)
  for l,t,r,b in event['rects']:
   for y in range(max(0,t),min(height,b)):
    for x in range(max(0,l),min(width,r)):pixels[y][x]=color
 def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
 raw=b''.join(b'\0'+bytes(c for rgb in row for c in rgb) for row in pixels)
 png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')
 (dest/'hud-preview.png').write_bytes(png)
 if args.host_only:return
 adapter=json.loads((gen/'renderer-adapter.json').read_text(encoding='utf-8'))
 for name,digest in adapter['output_sha256'].items():assert sha(gen/name)==digest,name
 # Other Plume code is identical to the archived 0.4.10 adapter.
 prior=ROOT/'out/reports/native-boot-0.4.10/source_snapshot/out/boot-switch/native-switch/plume_vulkan.cpp'
 assert sha(prior)==adapter['input_sha256']['plume_vulkan.cpp']
 old=method(prior.read_text(encoding='utf-8'),'void VulkanCommandList::barriers(');new=method(cpp,'void VulkanCommandList::barriers(')
 call=method(cpp,'void VulkanCommandList::barriers(')
 needle='            const auto access = eot::nx::ImageBarrierAccess(interfaceTexture->textureLayout, textureBarrier.layout,\n                interfaceTexture->barrierStages, stages, eot::nx::PreciseImageBarriersEnabled());\n            imageMemoryBarrier.srcAccessMask = access.source;\n            imageMemoryBarrier.dstAccessMask = access.destination;\n            eot::nx::NoteImageBarrier(access.precise);'
 replacement='            imageMemoryBarrier.srcAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT; // TODO\n            imageMemoryBarrier.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT; // TODO'
 assert new.count(needle)==1 and new.replace(needle,replacement)==old
 stripped=restore_libraries(cpp).replace('#include "renderer_barrier_policy.h"\n#include "renderer_options.h"\n','').replace(new,old)
 stripped=stripped.replace('#include "pipeline_cache.h"\n','').replace('vkCreateGraphicsPipelines(device->vk, eot::nx::PipelineCacheFor(device->vk, device->physicalDeviceProperties), 1, &pipelineInfo, nullptr, &vk);\n        eot::nx::PipelineCacheBuilt(device->vk, res == VK_SUCCESS);','vkCreateGraphicsPipelines(device->vk, VK_NULL_HANDLE, 1, &pipelineInfo, nullptr, &vk);').replace('            eot::nx::ShutdownPipelineCache(vk);\n','')
 assert stripped==prior.read_text(encoding='utf-8'),'Plume changes beyond image-access and separately verified pipeline cache integration'
 present=method((gen/'present.cpp').read_text(encoding='utf-8'),'void PresentCapturedLocked(')
 assert present.index('DrawFpsOverlay(')<present.index('RenderTextureLayout::PRESENT')
 assert present.index('FpsPresented(')>present.index('s.swap_chain->present(')
 assert 'FpsPresented(PerfNow(), PerfMsPerTick(), presented)' in present
 device=(gen/'device.cpp').read_text(encoding='utf-8');builder=method(device,'bool BuildPipelineLayout(')
 assert builder.count('eot::nx::TextureDescriptorCount()')==3
 assert 'TextureDescriptorCount(), s.host_msaa_samples' in device
 ring=(gen/'frame_ring.cpp').read_text(encoding='utf-8');allocate=method(ring,'u32 AllocateDescriptorSlot(')
 assert 's.descriptor_slot_used.size()' in allocate and 'NoteTextureDescriptor' in allocate
 # The cached shader code is unchanged; audit every SMOL-V variant for descriptor array lengths.
 embedding=json.loads((ROOT/'out/reports/native-shader-embedding.json').read_text(encoding='utf-8'))
 oldreceipt=json.loads((ROOT/'out/reports/native-boot-0.4.10/native-boot-build.json').read_text(encoding='utf-8'))
 validation=json.loads((ROOT/'out/reports/native-ubo-shader-validation.json').read_text(encoding='utf-8'))
 assert embedding['compressed_binary_sha256']==validation['compressed_binary_sha256']==sha(ROOT/'out/native/shader_spirv.zst')
 assert validation['previous_0_4_14_entries_and_variants_preserved']==14387
 source=ROOT/'sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/smol-v/source'
 exe=dest/'descriptor-audit.exe';subprocess.run([clang,'-std=c++23','-O2','-I'+str(source),str(ROOT/'tools/native_descriptor_audit.cpp'),str(source/'smolv.cpp'),'-o',str(exe)],check=True)
 entries,blob,_=load_split(ROOT/'out/native')
 with tempfile.TemporaryDirectory(prefix='descriptor-audit-',dir=ROOT/'out/native') as temp:
  work=Path(temp);assert work.resolve().is_relative_to((ROOT/'out/native').resolve())
  binary=work/'shaders.bin';binary.write_bytes(blob);rows=[f'{e[off]} {e[size]}' for e in entries.values() for off,size in PAIRS if e[size]]
  slots=work/'slots.txt';slots.write_text('\n'.join(rows)+'\n',encoding='ascii')
  descriptors=json.loads(subprocess.check_output([str(exe),str(binary),str(slots)],text=True));assert descriptors['modules']==34981 and descriptors['status']=='PASS'
 print(f"PASS: all {descriptors['modules']} shader variants accept the compact heap; new profiled shader cache validated",flush=True)
 mesa=ROOT/'sources/mesa-switch/src/nouveau/vulkan'
 assert 'static_assert(sizeof(struct nvk_sampled_image_descriptor) == 4' in (mesa/'nvk_descriptor_types.h').read_text()
 assert '#define NVK_MAX_CBUF_SIZE (1u << 16)' in (mesa/'nvk_private.h').read_text()
 assert 16384*4==65536 and 32768*4>65536
 # Actual code bytes, required calls and the compiled dependencies of changed consumers.
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro'
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';objdump=nm.replace('-nm.exe','-objdump.exe')
 symbols=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);data=elf.read_bytes();nd=nro.read_bytes();linked=[]
 names=['eot::nx::InitRendererOptions(','eot::nx::TextureDescriptorCount(','eot::nx::DrawFpsOverlay(','eot::nx::FpsPresented(','plume::VulkanCommandList::barriers(','eot::gpu::BindTextureSRVSwizzledLocked(','eot::gpu::PresentCapturedLocked(']
 for i,prefix in enumerate(names):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) T ('+re.escape(prefix)+r'[^\n]*)$',symbols);assert m,prefix
  address,size=int(m[1],16),int(m[2],16);code=elf_range(data,address,size);assert nd[address:address+size]==code
  asm=subprocess.check_output([objdump,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True)
  if prefix.endswith('BindTextureSRVSwizzledLocked('):assert '<eot::nx::NoteTextureDescriptor(' in asm
  if prefix.endswith('PresentCapturedLocked('):assert '<eot::nx::DrawFpsOverlay(' in asm and '<eot::nx::FpsPresented(' in asm
  (dest/f'method-{i}.asm').write_text(asm,encoding='utf-8');linked.append({'name':m[3],'address':hex(address),'code_sha256':hashlib.sha256(code).hexdigest()})
 for marker in (b'eot_switch_fps_counter = true',b'[nx_renderer]',b'eot_switch_precise_barriers = true',b'eot_switch_compact_heap = true'):assert marker in nd
 ninja=re.search(r'(?m)^CMAKE_MAKE_PROGRAM:FILEPATH=(.+)$',(build/'CMakeCache.txt').read_text())[1];dependencies={}
 for obj,headers in [('native-plume/CMakeFiles/plume.dir/__/native-switch/plume_vulkan.cpp.obj',['renderer_barrier_policy.h']),('CMakeFiles/eot_native_boot.dir/E_/edge_of_time_nx/native/fps_overlay.cpp.obj',['fps_meter.h']),('CMakeFiles/eot_native_core.dir/native-switch/present.cpp.obj',['fps_overlay.h'])]:
  deps=subprocess.check_output([ninja,'-C',str(build),'-t','deps',obj],text=True)
  for h in headers:assert (ROOT/'native'/h).as_posix().lower() in deps.replace(chr(92),'/').lower()
  dependencies[obj]=deps
 (dest/'compiled-dependencies.json').write_text(json.dumps(dependencies,indent=2)+'\n',encoding='utf-8')
 base=tomllib.loads((ROOT/'native/eot_native_boot.toml').read_text())
 profiles={'renderer_reference':{'eot_switch_precise_barriers','eot_switch_compact_heap'},'barriers_off':{'eot_switch_precise_barriers'},'heap_full':{'eot_switch_compact_heap'}}
 for name,diff in profiles.items():
  other=tomllib.loads((ROOT/f'native/eot_native_boot_{name}.toml').read_text());assert {k for k in base.keys()|other.keys() if base.get(k)!=other.get(k)}==diff
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':cases,'host_results':{k:re.search(r'PASS:.*',v)[0] for k,v in outputs.items()},'adapter':adapter,
 'new_shader_cache_validated':True,'all_shader_descriptor_arrays':descriptors,'descriptor_stride_bytes':4,'compact_heap_CBUF_size_bytes':65536,
 'mesa_source_sha256':{n:sha(mesa/n) for n in ['nvk_descriptor_types.h','nvk_descriptor_set_layout.c','nvk_nir_lower_descriptors.c','nvk_private.h']},
 'Plume_changed_only_image_access_masks':True,'stage_masks_buffer_masks_and_retirement_unchanged':True,'linked_methods':linked,'FPS_sampling_ms':500,'FPS_successful_presents_only':True,'FPS_pause_reset_ms':2000,'FPS_overlay_clear_calls_per_frame':2,
 'control_profiles_same_NRO':True,'stock_performance':'unverified','image_correctness':'unverified','capacity_tradeoff':'16384 vs 32768; heap-full profile restores original capacity; actual high-water logged'}
 (ROOT/'out/reports/native-renderer-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: exact linked NRO, native FPS overlay, image access policy, compiled consumers and independent reference profiles',flush=True)
if __name__=='__main__':main()
