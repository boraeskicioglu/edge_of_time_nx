"""Exercise actual library implementation and verify the exact linked NRO path."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,tomllib
from prepare_native_libraries import adapt_libraries,restore_libraries
from check_native_zcull import method,elf_range
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args()
 d=ROOT/f'out/reports/native-libraries-{VERSION}';d.mkdir(exist_ok=True,parents=True)
 source=(ROOT/'native/graphics_libraries.cpp').read_text(encoding='utf-8')
 # Compile the actual implementation, replacing logging only. Vulkan calls go
 # through test function pointers; the tests inspect the structures passed out.
 code=re.sub(r'^#include "core/logging.h"\n','',source,flags=re.M)
 (d/'actual-graphics-libraries.inc').write_text(code,encoding='utf-8')
 exe=d/'libraries-test.exe'
 subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-DNOMINMAX',
  *['-I'+str(p) for p in (ROOT/'native',ROOT/'sources/volk-switch',ROOT/'out/mesa/sdk/include',d)],
  str(ROOT/'tools/native_libraries_test.cpp'),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe)],text=True);print(output.strip(),flush=True)
 cases=int(re.search(r'PASS: (\d+)',output)[1]);(d/'host-result.txt').write_text(output,encoding='utf-8')
 for f in (ROOT/'native').glob('*.toml'):
  c=tomllib.loads(f.read_text(encoding='utf-8'));assert c['eot_switch_pipeline_libraries']==('libraries_off' not in f.name)
 baseline=tomllib.loads((ROOT/'native/eot_native_boot_720p_stock.toml').read_text(encoding='utf-8'))
 off=tomllib.loads((ROOT/'native/eot_native_boot_libraries_off.toml').read_text(encoding='utf-8'))
 assert {k for k in baseline.keys()|off.keys() if baseline.get(k)!=off.get(k)}=={'eot_switch_pipeline_libraries'}
 if a.host_only:return
 g=ROOT/'out/boot-switch/native-switch';plume=(g/'plume_vulkan.cpp').read_text(encoding='utf-8')
 prior=ROOT/'out/reports/native-boot-0.4.15/source_snapshot/out/boot-switch/native-switch/plume_vulkan.cpp'
 assert restore_libraries(plume)==prior.read_text(encoding='utf-8')
 assert adapt_libraries(prior.read_text(encoding='utf-8'))==plume
 # Every other graphics command, barriers, render-pass construction, ZCULL,
 # layouts and descriptors are byte-identical to the previous verified release.
 release=method(plume,'void VulkanDevice::release(')
 assert release.index('ShutdownGraphicsLibraries(')<release.index('ShutdownPipelineCache(')<release.index('vkDestroyDevice(')
 create=method(plume,'VulkanDevice::VulkanDevice(')
 assert create.index('vkGetPhysicalDeviceFeatures2(')<create.index('const bool librariesSupported')<create.index('vkCreateDevice(')<create.index('ConfigureGraphicsLibraries(')
 for sig in ('VulkanShader::~VulkanShader(','VulkanPipelineLayout::~VulkanPipelineLayout('):assert 'ResetGraphicsLibraries(' in method(plume,sig)
 main_source=(ROOT/'native/main.cpp').read_text(encoding='utf-8')
 assert main_source.index('eot::gpu::PsoCachePrecache();')<main_source.index('eot::nx::GraphicsLibrariesBeginGameplay();')<main_source.index('entering real recompiled guest')
 assert 'GraphicsLibrariesEnabled(){return REXCVAR_GET(eot_switch_pipeline_libraries);}' in (ROOT/'native/renderer_options.cpp').read_text(encoding='utf-8')
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';ed=elf.read_bytes();nd=nro.read_bytes()
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';obj=nm.replace('-nm.exe','-objdump.exe')
 symbols=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,prefix in enumerate(('eot::nx::CreateGraphicsPipeline(','eot::nx::GraphicsLibraryKeys(','eot::nx::ConfigureGraphicsLibraries(','eot::nx::ShutdownGraphicsLibraries(','eot::nx::ResetGraphicsLibraries(','plume::VulkanGraphicsPipeline::VulkanGraphicsPipeline(','plume::VulkanDevice::VulkanDevice(','plume::VulkanShader::~VulkanShader(','plume::VulkanPipelineLayout::~VulkanPipelineLayout(','eot::nx::GraphicsLibrariesBeginGameplay(','EotNativeApp::OnPreLaunchModule(')):
  matches=list(re.finditer(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [TtWw] ('+re.escape(prefix)+r'[^\n]*)$',symbols));assert matches,prefix
  # C++ exposes deleting and complete destructors under the same demangled
  # name. Inspect the complete body; the tiny deleting wrapper delegates to it.
  m=max(matches,key=lambda row:int(row[2],16))
  address,size=int(m[1],16),int(m[2],16);raw=elf_range(ed,address,size);assert nd[address:address+size]==raw
  assembly=subprocess.check_output([obj,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True)
  (d/f'method-{i}.asm').write_text(assembly,encoding='utf-8')
  if i==5:assert 'CreateGraphicsPipeline(' in assembly and 'PipelineCacheFor(' in assembly
  if i==6:assert 'ConfigureGraphicsLibraries(' in assembly
  if i in (7,8):assert 'ResetGraphicsLibraries(' in assembly
  if i==10:assert assembly.index('PsoCachePrecache(')<assembly.index('GraphicsLibrariesBeginGameplay(')
  linked.append({'name':m[3],'address':hex(address),'code_sha256':hashlib.sha256(raw).hexdigest()})
 for marker in (b'[nx_gpl]',b'eot_switch_pipeline_libraries',b'static state and specialization preserved'):assert marker in nd
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':cases,
  'linked_methods':linked,'previous_plume_sha256':sha(prior),'part_limit':4096,
  'all_prior_draw_barrier_descriptor_renderpass_code_unchanged':True,'specialization_constants_keyed_by_value':True,
  'known_boot_prewarmed_pipelines_remain_fully_optimized':True,
  'shader_and_layout_handle_recycling_resets_libraries':True,'failure_and_unsupported_fallback':'original complete pipeline; no skipped draws',
  'hardware_first_use_hitch_reduction':'unverified','hardware_sustained_GPU_cost':'unverified',
  'scope':'actual implementation with mocked Vulkan; Switch GPU correctness and speed require device test'}
 (ROOT/'out/reports/native-libraries-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: feature gate, reversible Plume adapter and exact linked NRO library consumers',flush=True)
if __name__=='__main__':main()
