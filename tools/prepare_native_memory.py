"""Checked Switch cache-retention limits and shared-VMA diagnostics.
Only retention constants change; original eviction, alias flushing, recycling,
command submission and fence-delayed graveyards remain byte-for-byte intact.
"""
from pathlib import Path
import argparse,hashlib,json
PINS={'frame_ring.cpp':'721f3f9555025d21763325929caa1903bd069722cb7d474711d6f000ea173394',
 'textures.cpp':'23494586660d53616d481c14f30b0b8e53a335ef6ffd0aec52c75d52b9db3f34',
 'memory_report.cpp':'e578d1d3f556605def53c2a77e219e2df93dfe7419559bf238eb7a5f64147709'}

def write(p,s):
 if not p.exists() or p.read_text(encoding='utf-8')!=s:p.write_text(s,encoding='utf-8',newline='\n')
def edit(s,old,new):
 if s.count(old)!=1:raise ValueError('Reviewed cache adapter anchor changed: '+old[:90])
 return s.replace(old,new)
def prepare(root,out):
 out.mkdir(parents=True,exist_ok=True); result={}
 for name,pin in PINS.items():
  s=(root/'sources/EdgeOfTimeRecomp/src/gpu'/name).read_text(encoding='utf-8')
  if hashlib.sha256(s.encode()).hexdigest()!=pin:raise ValueError('Unreviewed upstream '+name)
  if name=='frame_ring.cpp':
   s=edit(s,'kHostTexturePoolSeconds = 10.0','kHostTexturePoolSeconds = 3.0')
   s=edit(s,'kHostTexturePoolMax = 192','kHostTexturePoolMax = 64')
   s=edit(s,'kHostTexturePoolMaxBytes = 256ull << 20','kHostTexturePoolMaxBytes = 64ull << 20')
  elif name=='textures.cpp':
   s=edit(s,'kUploadedTextureIdleSeconds = 300.0','kUploadedTextureIdleSeconds = 30.0')
  else:
   s=edit(s,'#include <plume_render_interface.h>','#include <plume_render_interface.h>\n#include <plume_vulkan.h>\n#include "vma_diagnostics.h"')
   code=(root/'native/vma_diagnostics.inc').read_text(encoding='utf-8')
   s=edit(s,'namespace eot::gpu {',code+'\nnamespace eot::gpu {')
   s=edit(s,'  const Census c = TakeCensus(s);\n#if defined(EOT_D3D12)\n  auto *device',
     '  const Census c = TakeCensus(s);\n  eot::nx::LogGpuMemory(s.device.get(), "periodic");\n#if defined(EOT_D3D12)\n  auto *device')
  write(out/name,s); result[name]=hashlib.sha256(s.encode()).hexdigest()
 # Input already passed the pinned Horizon device adapter.
 p=out/'device.cpp';s=p.read_text(encoding='utf-8')
 s=edit(s,'#include <switch.h>','#include <switch.h>\n#include "vma_diagnostics.h"')
 old='#else\n  (void)device;\n#endif\n}\n\nstd::unique_ptr<plume::RenderBuffer>\nCreateHostBuffer'
 new='''#else
  // Throttle allocation-failure diagnostics across callers; no waits or cleanup here.
  static std::atomic<u64> next_report{0};
  const u64 now = armGetSystemTick();
  u64 next = next_report.load(std::memory_order_relaxed);
  if (now >= next && next_report.compare_exchange_strong(next, now + 5 * armGetSystemTickFreq(),
                                                        std::memory_order_relaxed))
    eot::nx::LogGpuMemory(device, "creation-failed");
#endif
}

std::unique_ptr<plume::RenderBuffer>
CreateHostBuffer'''
 s=edit(s,old,new);write(p,s);result['device.cpp']=hashlib.sha256(s.encode()).hexdigest()
 write(out/'memory-adapter.json',json.dumps({'upstream_sha256':PINS,'adapted_sha256':result,
  'unused_uploaded_seconds':30,'resolve_owned_seconds_unchanged':30,
  'recycle_pool_MiB':64,'recycle_pool_max':64,'recycle_idle_seconds':3,
  'actual_retirement_and_GPU_fences_unchanged':True},indent=2)+'\n')
 print('Switch cache: unused uploads 30s; recycle pool 64 MiB/64 entries/3s; shared VMA heap statistics')

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
 a=ap.parse_args();prepare(a.root,a.output)