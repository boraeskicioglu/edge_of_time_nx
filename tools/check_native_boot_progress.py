"""Exercise actual startup renderer/budget and check final NRO consumers."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,tomllib
from check_native_zcull import method,elf_range
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--host-only',action='store_true');a=p.parse_args()
 d=ROOT/f'out/reports/native-boot-progress-{VERSION}';d.mkdir(exist_ok=True,parents=True)
 src=(ROOT/'native/boot_progress.cpp').read_text(encoding='utf-8')
 actual=re.sub(r'^#include[^\n]*\n','',src,flags=re.M)
 actual=re.sub(r'REXCVAR_DEFINE_INT32.*?\.lifecycle\(.*?\);','',actual,flags=re.S)
 assert actual.count('using Clock=std::chrono::steady_clock;')==1
 actual=actual.replace('using Clock=std::chrono::steady_clock;','using Clock=TestClock;')
 (d/'actual-boot-progress.inc').write_text(actual,encoding='utf-8')
 exe=d/'boot-progress-test.exe'
 subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-I'+str(ROOT/'native'),'-I'+str(d),str(ROOT/'tools/native_boot_progress_test.cpp'),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe),str(d/'screen-rects.json')],text=True);print(output.strip(),flush=True)
 cases=int(re.search(r'PASS: (\d+)',output)[1]);(d/'host-result.txt').write_text(output,encoding='utf-8')
 # Draw the exact clear rectangles captured by the mocked command list.
 import struct,zlib
 width,height=1280,720;pixels=bytearray(bytes([6,9,14])*width*height)
 for l,t,r,b in json.loads((d/'screen-rects.json').read_text(encoding='utf-8')):
  for y in range(t,b):pixels[(y*width+l)*3:(y*width+r)*3]=bytes([204,230,255])*(r-l)
 def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v)&0xffffffff)
 rows=b''.join(b'\0'+pixels[y*width*3:(y+1)*width*3] for y in range(height))
 (d/'startup-preview.png').write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))
 if a.host_only:return
 s=(ROOT/'native/main.cpp').read_text(encoding='utf-8')
 assert s.index('BeginBootProgress();')<s.index('eot::gpu::PsoCachePrecache();')<s.index('EndBootProgress();')<s.index('GraphicsLibrariesBeginGameplay();')<s.index('entering real recompiled guest')
 pipeline=(ROOT/'out/boot-switch/native-switch/pipeline_cache.cpp').read_text(encoding='utf-8');warm=method(pipeline,'void PsoCachePrecache(')
 assert warm.index('PrewarmContinue(rows)')<warm.index('BuildPipelineFromRecord(')
 for forbidden in ('FpsPresented(', 'RendererPresented(', 'guest_frames', 'GpuTiming', 'createShader', 'createGraphicsPipeline'):assert forbidden not in src
 assert 'waitForCommandFence' in src and 's.render_semaphores[image].get()' in src
 for f in (ROOT/'native').glob('*.toml'):
  options=tomllib.loads(f.read_text(encoding='utf-8'));assert options['eot_switch_prewarm_budget_ms']==6000
  assert options['eot_switch_pixel_specialization']==('pixel_experimental' in f.name)
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';ed=elf.read_bytes();nd=nro.read_bytes()
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';obj=nm.replace('-nm.exe','-objdump.exe')
 symbols=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,prefix in enumerate(('eot::nx::BeginBootProgress(','eot::nx::PrewarmContinue(','eot::nx::EndBootProgress(','eot::gpu::PsoCachePrecache(','EotNativeApp::OnPreLaunchModule(')):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [TtWw] ('+re.escape(prefix)+r'[^\n]*)$',symbols);assert m,prefix
  addr,size=int(m[1],16),int(m[2],16);code=elf_range(ed,addr,size);assert nd[addr:addr+size]==code
  asm=subprocess.check_output([obj,'-d','--demangle',f'--start-address={addr}',f'--stop-address={addr+size}',str(elf)],text=True);(d/f'method-{i}.asm').write_text(asm,encoding='utf-8')
  if i==3:assert 'PrewarmContinue(' in asm
  if i==4:assert asm.index('BeginBootProgress(')<asm.index('PsoCachePrecache(')<asm.index('EndBootProgress(')
  linked.append({'name':m[3],'address':hex(addr),'code_sha256':hashlib.sha256(code).hexdigest()})
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':cases,'linked_methods':linked,
  'default_shader_rewrite_disabled':True,'startup_presents_excluded_from_game_FPS':True,'independent_command_list_and_fence':True,
  'per_image_present_semaphores_retained':True,'budget_ms':6000,'driver_call_interruptible':False,'hardware_boot_result':'unverified'}
 (ROOT/'out/reports/native-boot-progress-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: actual boot progress lifetime, budget and exact NRO launch sequence',flush=True)
if __name__=='__main__':main()
