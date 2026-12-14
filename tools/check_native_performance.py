"""Exercise actual capture/replay lookup and query lifecycle, then verify linked consumers."""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,subprocess,tomllib
from check_native_zcull import method,elf_range
from prepare_native_performance import PINS
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args()
 build=ROOT/'out/boot-switch';gen=build/'native-switch';dest=ROOT/f'out/reports/native-performance-{VERSION}'
 dest.mkdir(parents=True,exist_ok=True)
 original=ROOT/'sources/EdgeOfTimeRecomp/src/gpu'
 for name,pin in PINS.items():assert hashlib.sha256((original/name).read_text(encoding='utf-8').encode()).hexdigest()==pin
 textures=(gen/'textures.cpp').read_text(encoding='utf-8');timing=(gen/'gpu_timing.cpp').read_text(encoding='utf-8')
 # The storage matching, alias propagation, copy, retirement and image construction
 # body after descriptor selection is identical to the reviewed original.
 old=(original/'textures.cpp').read_text(encoding='utf-8')
 suffix=method(old,'GuestTexture *GetGuestTexture(').split('  auto &slot = s.textures[header_va];',1)[1]
 actual=method(textures,'GuestTexture *GetGuestTextureWords(').split('  auto &slot = s.textures[header_va];',1)[1]
 assert suffix==actual,'Texture identity/lifetime body changed unexpectedly'
 functions=[method(old,'bool ReadFetch('),method(textures,'bool CaptureTextureFetch('),
  method(textures,'GuestTexture *GetGuestTexture('),method(textures,'GuestTexture *GetGuestTextureWords(')]
 for signature in ['void WriteMark(','void GpuTimingFrameBegin(','void GpuTimingMark(','bool DiagFrameNow(',
                    'bool GpuTimingDiagActive(','void GpuTimingDiagMark(','void GpuTimingFrameEnd(']:
  functions.append(method(timing,signature))
 (dest/'actual-performance.inc').write_text('\n\n'.join(functions).replace('\\n','\n')+'\n',encoding='utf-8')
 scale=re.search(r'  const double timestamp_ms = period \* 1\.627 \* 1e-6;',timing)[0]
 (dest/'actual-timestamp-scale.inc').write_text(scale+'\n',encoding='utf-8')
 test=dest/'native_performance_test.cpp';shutil.copy2(ROOT/'tools'/test.name,test)
 exe=dest/'performance-test.exe';clang='C:/Program Files/LLVM/bin/clang++.exe'
 subprocess.run([clang,'-std=c++23','-O2',str(test),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe)],text=True);assert 'PASS:' in output
 (dest/'host-result.txt').write_text(output,encoding='utf-8');print(output.strip())
 present=(gen/'present.cpp').read_text(encoding='utf-8');resolve=(gen/'resolve.cpp').read_text(encoding='utf-8')
 assert 'CaptureTextureFetch(front_buffer_texture_va, enqueue.cmd().presentFetch);' in method(present,'void Video::Present(')
 assert 'GetGuestTextureWords(s, front_buffer_texture_va, front_fetch)' in method(present,'void PresentCapturedLocked(')
 assert method(present,'void PresentCapturedLocked(').index('PreloadAnnouncedTextures')<method(present,'void PresentCapturedLocked(').index('GuestTexture *front')
 assert 'CaptureTextureFetch(dest_texture_va, pk.destFetch);' in method(resolve,'bool CaptureResolve(')
 assert 'GetGuestTextureWords(s, dest_texture_va, pk.destFetch, false)' in method(resolve,'void ReplayResolveLocked(')
 assert 'GetGuestTextureWords(s, pk.destVa, pk.destFetch, false)' in method(resolve,'static void ClearResolveDestination(')
 assert 'PresentCapturedLocked(s, c.va, c.presentFetch)' in (gen/'render_thread.cpp').read_text(encoding='utf-8')
 # Exactly these Collect conversions use corrected deltas, including diagnostic microseconds.
 collect=method(timing,'void GpuTimingCollect(')
 assert '* 1e-6' in scale and 'static_cast<double>(v) * period' not in collect
 assert collect.count('* timestamp_ms')==7,collect.count('* timestamp_ms')
 if a.host_only:return
 receipt=json.loads((gen/'performance-adapter.json').read_text(encoding='utf-8'))
 for name,digest in receipt['adapted_sha256'].items():assert sha(gen/name)==digest,name
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro'
 raw=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);data=elf.read_bytes();nd=nro.read_bytes()
 linked=[];objdump=nm.replace('-nm.exe','-objdump.exe')
 for i,prefix in enumerate(['eot::gpu::CaptureTextureFetch(','eot::gpu::GetGuestTextureWords(',
  'eot::gpu::PresentCapturedLocked(','eot::gpu::ReplayResolveLocked(','eot::gpu::GpuTimingFrameBegin(',
  'eot::gpu::GpuTimingCollect(','rex::runtime::InvalidFunctionTrap(']):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [Tt] ('+re.escape(prefix)+r'[^\n]*)$',raw);assert m,prefix
  address,length=int(m[1],16),int(m[2],16);code=elf_range(data,address,length)
  assert nd[address:address+length]==code,'NRO differs from checked ELF'
  asm=subprocess.check_output([objdump,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+length}',str(elf)],text=True)
  if i==6:assert 'rex::FlushLogging()' in asm and '<fprintf>' in asm
  (dest/f'method-{i}.asm').write_text(asm,encoding='utf-8')
  linked.append({'name':m[3],'address':hex(address),'sha256':hashlib.sha256(code).hexdigest()})
 # All native core consumers must compile with the new packet ABI header. The
 # build definition invalidates old depfiles that predated the header override.
 ninja=re.search(r'(?m)^CMAKE_MAKE_PROGRAM:FILEPATH=(.+)$',(build/'CMakeCache.txt').read_text(encoding='utf-8'))[1]
 consumers=[]
 objects=(gen/'core-objects.txt').read_text(encoding='utf-8').splitlines()
 for obj in objects:
  dep=subprocess.check_output([ninja,'-C',str(build),'-t','deps',Path(obj).relative_to(build).as_posix()],text=True).replace(chr(92),'/').lower()
  if '/gpu/render_thread.h' in dep:
   assert (gen/'gpu/render_thread.h').as_posix().lower() in dep,obj
   assert (original/'render_thread.h').as_posix().lower() not in dep,obj
   consumers.append(obj)
 boot_obj='CMakeFiles/eot_native_boot.dir/E_/edge_of_time_nx/sources/EdgeOfTimeRecomp/src/gpu/imgui_overlay.cpp.obj'
 dep=subprocess.check_output([ninja,'-C',str(build),'-t','deps',boot_obj],text=True).replace(chr(92),'/').lower()
 assert (gen/'gpu/render_thread.h').as_posix().lower() in dep
 assert (original/'render_thread.h').as_posix().lower() not in dep
 consumers.append(boot_obj)
 assert len(consumers)>=12,len(consumers)
 (dest/'packet-header-consumers.json').write_text(json.dumps(consumers,indent=2)+'\n',encoding='utf-8')
 assert b'[nx_config]' in nd and b'[nx_guest_dispatch]' in nd and b'[nx_gpu_timing]' in nd
 baseline=tomllib.loads((ROOT/'native/eot_native_boot.toml').read_text(encoding='utf-8'))
 ref=tomllib.loads((ROOT/'native/eot_native_boot_timing_reference.toml').read_text(encoding='utf-8'))
 assert {k for k in baseline.keys()|ref.keys() if baseline.get(k)!=ref.get(k)}=={'eot_switch_gpu_categories','eot_switch_gpu_reset_used'}
 report={'version':VERSION,'nro_sha256':sha(nro),'elf_sha256':sha(elf),'policy':receipt,
  'host_assertions':int(re.search(r'PASS: (\d+)',output)[1]),'host_result':output.strip(),
  'actual_texture_lifetime_and_identity_body_unchanged':True,'linked_methods':linked,
  'packet_header_consumer_count':len(consumers),'nvk_delta_conversion_sites':7,
  'black_frame_resolution':'hardware_unverified','fps_gain':'hardware_unverified',
  'previous_play_dispatch_crash':'unknown target; unbuffered diagnostic added'}
 (ROOT/'out/reports/native-performance-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: exact NRO/ELF code, packet ABI consumers, descriptor capture paths, query controls and crash diagnostics')
if __name__=='__main__':main()
