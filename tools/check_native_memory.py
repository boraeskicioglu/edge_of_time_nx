"""Validate bounded cache retention and unchanged original fence retirement paths."""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,subprocess,tomllib
from check_native_zcull import method,elf_range
from prepare_native_memory import PINS
from prepare_native_performance import texture_snapshot
from prepare_native_sampler import adapt_sampler
from prepare_native_uniforms import adapt_ring
from prepare_native_renderer_optimization import adapt_ring as adapt_renderer_ring
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--build',type=Path,default=ROOT/'out/boot-switch')
 ap.add_argument('--devkitpro',type=Path,default=Path('F:/msys2/opt/devkitpro'))
 ap.add_argument('--clang',type=Path,default=Path('C:/Program Files/LLVM/bin/clang++.exe'));a=ap.parse_args()
 build=a.build;gen=build/'native-switch';dest=ROOT/f'out/reports/native-memory-{VERSION}';dest.mkdir(parents=True,exist_ok=True)
 changes={'frame_ring.cpp':[('kHostTexturePoolSeconds = 10.0','kHostTexturePoolSeconds = 3.0'),
  ('kHostTexturePoolMax = 192','kHostTexturePoolMax = 64'),('kHostTexturePoolMaxBytes = 256ull << 20','kHostTexturePoolMaxBytes = 64ull << 20')],
  'textures.cpp':[('kUploadedTextureIdleSeconds = 300.0','kUploadedTextureIdleSeconds = 30.0')]}
 for name,edits in changes.items():
  orig=(ROOT/'sources/EdgeOfTimeRecomp/src/gpu'/name).read_text();expected=orig
  assert hashlib.sha256(orig.encode()).hexdigest()==PINS[name]
  for old,new in edits:assert expected.count(old)==1;expected=expected.replace(old,new)
  if name=='textures.cpp':expected=adapt_sampler(texture_snapshot(expected))
  if name=='frame_ring.cpp':expected=adapt_renderer_ring(adapt_ring(expected))
  assert (gen/name).read_text()==expected,'Unexpected eviction/lifecycle change in '+name
 adapter=json.loads((gen/'memory-adapter.json').read_text())
 for name,digest in adapter['adapted_sha256'].items():assert sha(gen/name)==digest,name
 ring=(gen/'frame_ring.cpp').read_text()
 names=['void TrimHostTexturePool(','void AdvanceAndWaitReused(','void ParkTexture(',
  'void ParkView(','void ParkFramebuffer(','void ParkBuffer(','void ParkHostTexture(',
  'void DestroyHostTexture(VideoState &s, HostTexture &host) {','void EvictHostTexturePool(']
 constants=re.findall(r'constexpr (?:f64|size_t|u64) kHostTexturePool\w+ = [^;]+;',ring)
 age=method((ROOT/'sources/EdgeOfTimeRecomp/src/gpu/device.h').read_text(),'inline f64 FrameAgeSeconds(')
 actual='\n'.join(constants)+'\n'+age+'\n'+'\n\n'.join(method(ring,n) for n in names)
 (dest/'actual-retirement.inc').write_text(actual,encoding='utf-8')
 test=dest/'native_memory_retirement_test.cpp';shutil.copy2(ROOT/'tools'/test.name,test)
 exe=dest/'retirement-test.exe';subprocess.run([str(a.clang),'-std=c++23','-O2',str(test),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe)],text=True)
 assert 'PASS: 12 actual cache retirement cases' in output
 (dest/'host-result.txt').write_text(output,encoding='utf-8')
 suffix='.exe' if os.name=='nt' else '';nm=a.devkitpro/'devkitA64/bin'/('aarch64-none-elf-nm'+suffix)
 objdump=nm.with_name(nm.name.replace('nm','objdump'));elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro'
 raw=subprocess.check_output([str(nm),'-S','-C','--defined-only',str(elf)],text=True);data=elf.read_bytes();nd=nro.read_bytes()
 for api in ('vmaGetMemoryProperties','vmaGetHeapBudgets'):
  assert len(re.findall(r'(?m)^[0-9a-f]+ [0-9a-f]+ T '+api+'$',raw))==1,'Shared SDK diagnostic API absent/duplicated'
 linked=[]
 for i,prefix in enumerate(('eot::nx::LogGpuMemory(', 'eot::gpu::AdvanceAndWaitReused(',
   'eot::gpu::ParkHostTexture(', 'eot::gpu::EvictStaleGuestTextures(')):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) T ('+re.escape(prefix)+r'[^\n]*)$',raw);assert m,prefix
  addr,size,name=int(m[1],16),int(m[2],16),m[3];code=elf_range(data,addr,size)
  assert nd[addr:addr+size]==code,'NRO retirement/diagnostic differs from ELF'
  asm=subprocess.check_output([str(objdump),'-d','--demangle',f'--start-address={addr}',f'--stop-address={addr+size}',str(elf)],text=True)
  if i==0:assert '<vmaGetHeapBudgets>' in asm and '<vmaGetMemoryProperties>' in asm
  (dest/f'method-{i}.asm').write_text(asm,encoding='utf-8');linked.append({'name':name,'address':hex(addr),'code_sha256':hashlib.sha256(code).hexdigest()})
 ninja=re.search(r'(?m)^CMAKE_MAKE_PROGRAM:FILEPATH=(.+)$',(build/'CMakeCache.txt').read_text())[1]
 dependencies={}
 for name in ('frame_ring.cpp','textures.cpp','memory_report.cpp','device.cpp'):
  obj=f'CMakeFiles/eot_native_core.dir/native-switch/{name}.obj'
  deps=subprocess.check_output([ninja,'-C',str(build),'-t','deps',obj],text=True)
  assert (gen/name).as_posix().lower() in deps.replace(chr(92),'/').lower()
  if name in ('device.cpp','memory_report.cpp'):
   headers=[l.strip().replace(chr(92),'/').lower() for l in deps.splitlines() if l.strip().endswith('vk_mem_alloc.h')]
   assert headers==[(ROOT/'sources/sa2-nx/sdk/thirdparty/vulkan-memory-allocator/include/vk_mem_alloc.h').as_posix().lower()]
  dependencies[name]=deps
 (dest/'compiled-dependencies.json').write_text(json.dumps(dependencies,indent=2)+'\n')
 for name in ('eot_native_boot.toml','eot_native_boot_540p.toml','eot_native_boot_zcull_off.toml'):
  config=tomllib.loads((ROOT/'native'/name).read_text());assert config['eot_vram_report_seconds']==15
 assert b'eot_vram_report_seconds = 15' in nd and b'[nx_memory]' in nd
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'policy':adapter,
  'host_cases':12,'host_result':output.strip(),'actual_original_retirement_functions':names,
  'unused_texture_eviction_and_recycle_only_constant_edits':True,'shared_sdk_VMA_diagnostics':True,
  'memory_report_seconds':15,'linked_methods':linked,'hardware_oom_resolution':'unverified'}
 (ROOT/'out/reports/native-memory-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(output.strip());print('PASS: retention constants and fence-delayed UBO reset; exact NRO/ELF methods and SDK VMA header verified')
if __name__=='__main__':main()