"""Verify actual bounded CPU window, registered flags and native profiler consumers."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,subprocess,tomllib
from check_native_zcull import method,elf_range
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--host-only',action='store_true');a=p.parse_args();d=ROOT/f'out/reports/native-cpu-profile-{VERSION}';d.mkdir(parents=True,exist_ok=True)
 source=(ROOT/'native/gpu_workload.cpp').read_text(encoding='utf-8');source=re.sub(r'^#include[^\n]*\n','',source,flags=re.M);(d/'actual-gpu-workload.inc').write_text(source,encoding='utf-8')
 test=d/'native_cpu_profile_test.cpp';shutil.copy2(ROOT/'tools'/test.name,test);exe=test.with_suffix('.exe')
 subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-I'+str(ROOT/'native'),str(test),'-o',str(exe)],check=True)
 result=subprocess.check_output([str(exe)],text=True);print(result.strip(),flush=True);(d/'host-result.txt').write_text(result,encoding='utf-8')
 normal=tomllib.loads((ROOT/'native/eot_native_boot_720p_stock.toml').read_text(encoding='utf-8'));diag=tomllib.loads((ROOT/'native/eot_native_boot_cpu_profile.toml').read_text(encoding='utf-8'))
 assert {k for k in normal.keys()|diag.keys() if normal.get(k)!=diag.get(k)}=={'switch_profile_stacks'}
 assert diag['switch_profile_stacks'] and not normal['switch_profile_stacks']
 for f in (ROOT/'native').glob('*.toml'):
  c=tomllib.loads(f.read_text(encoding='utf-8'));assert c['switch_profile_stacks']==f.name.endswith('_cpu_profile.toml')
 main_cpp=(ROOT/'native/main.cpp').read_text(encoding='utf-8')
 assert 'REXCVAR_DEFINE_BOOL(switch_profile_stacks, false' in main_cpp and 'REXCVAR_DEFINE_BOOL(switch_profile_report, true' in main_cpp
 if a.host_only:return
 build=ROOT/'out/boot-switch';prof=(build/'eot-switch-diagnostics/switch_perf.cpp').read_text(encoding='utf-8')
 assert 'sample_window.Update(sampling_requested, scene_ready, armGetSystemTick(), tick_freq)' in prof
 assert 'EotSwitchPerfSceneReady()' in prof and 'EOT stack sampling started in main scene' in prof
 assert 'v == "false" || v == "0" || set_explicitly' in prof
 elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';ed=elf.read_bytes();nd=nro.read_bytes();nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';objdump=nm.replace('-nm.exe','-objdump.exe');symbols=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,name in enumerate(['EotSwitchPerfSceneReady','eot::nx::RendererPresented(','eot::nx::NoteMainSceneDraw(']):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [Tt] ('+re.escape(name)+(r'[^\n]*' if name.endswith('(') else '')+r')$',symbols);assert m,name
  address,size=int(m[1],16),int(m[2],16);code=elf_range(ed,address,size);assert nd[address:address+size]==code
  asm=subprocess.check_output([objdump,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True);(d/f'method-{i}.asm').write_text(asm,encoding='utf-8')
  if i==1:assert 'RexSwitchPerfCount' in asm
  linked.append({'name':m[3],'address':hex(address),'code_sha256':hashlib.sha256(code).hexdigest()})
 for marker in [b'switch_profile_stacks = false',b'EOT stack sampling started in main scene',b'EOT stack sampling stopped after 30 s']:assert marker in nd
 ninja=re.search(r'(?m)^CMAKE_MAKE_PROGRAM:FILEPATH=(.+)$',(build/'CMakeCache.txt').read_text(encoding='utf-8'))[1]
 obj='rexglue-sdk/CMakeFiles/rexglue_switch_startup.dir/__/eot-switch-diagnostics/switch_perf.cpp.obj'
 deps=subprocess.check_output([ninja,'-C',str(build),'-t','deps',obj],text=True)
 assert (ROOT/'native/profile_window.h').as_posix().lower() in deps.replace(chr(92),'/').lower();(d/'compiled-dependencies.txt').write_text(deps,encoding='utf-8')
 r={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':int(re.search(r'PASS: (\d+)',result)[1]),'host_result':result.strip(),'linked_methods':linked,'normal_sampling':False,'diagnostic_window_seconds':30,'interval_ms':10,'starts_after_4096_main_draws':True,'note':'CPU profile pauses threads; use separate diagnostic run, not FPS comparison'}
 (ROOT/'out/reports/native-cpu-profile-regression.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');print('PASS: exact NRO CPU flags, native presents and bounded scene-gated profiler',flush=True)
if __name__=='__main__':main()
