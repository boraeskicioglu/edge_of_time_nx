"""Optional secondary-camera cost control, with unchanged main scene and exact NRO."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,tomllib
from check_native_zcull import method,elf_range
from prepare_native_camera import restore_camera
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args()
 g=ROOT/'out/boot-switch/native-switch';d=ROOT/f'out/reports/native-camera-{VERSION}';d.mkdir(parents=True,exist_ok=True)
 surf=(g/'surfaces.cpp').read_text(encoding='utf-8');old=restore_camera(surf)
 prior=ROOT/'out/reports/native-boot-0.4.16/source_snapshot/out/boot-switch/native-switch/surfaces.cpp'
 assert old==prior.read_text(encoding='utf-8')
 pre=(ROOT/'tools/native_gpu_budget_test.cpp').read_text(encoding='utf-8').split('int main(){')[0]
 pre=pre.replace('struct Settings { static int ShadowMapSize(){return requestedSize;} };','int pipPercent=50;float cameraScale=1;\nnamespace eot::nx {float SecondaryCameraScale(){return cameraScale;}}\nstruct Settings {static int ShadowMapSize(){return requestedSize;}static int PipScalePercent(){return pipPercent;}};')
 settings=(g/'gpu/settings.h').read_text(encoding='utf-8');draw=(g/'draw.cpp').read_text(encoding='utf-8');resolve=(g/'resolve.cpp').read_text(encoding='utf-8')
 functions=[method(settings,x) for x in ('inline f32 ShadowMapTargetScale(','inline i32 ScalePxBy(','inline u32 ScaleDimBy(')]
 functions+=[method(draw,'ViewportInfo ComputeViewport('),method(resolve,'bool MirrorAtScale(')]
 pre=pre.replace('#include "actual-gpu-budget.inc"','\n'.join(functions))
 pre+='\nstruct GuestSurface {u32 width=0,height=0,msaaSamples=1,baseTile=0,colorFormat=5;bool isDepth=false;};\n'
 signatures=('static bool IsTextureCameraShape(','static float TextureCameraScale(','static bool TextureCameraWide(','static void HostAllocationSize(','float SurfaceRenderScale(')
 pre+='constexpr u32 kTextureCameraWideFrom=kGuestRenderWidth*4/5;\n'
 pre+='\n'.join(method(surf,x) for x in signatures)+'\n'
 ref='\n'.join(method(old,x) for x in signatures)
 for name in ('IsTextureCameraShape','TextureCameraScale','TextureCameraWide','HostAllocationSize','SurfaceRenderScale'):ref=ref.replace(name+'(','Reference'+name+'(')
 pre+=ref+'\n';(d/'camera-prelude.inc').write_text(pre,encoding='utf-8')
 exe=d/'camera-test.exe';subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-I'+str(ROOT/'native'),'-I'+str(d),str(ROOT/'tools/native_camera_test.cpp'),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe)],text=True);print(output.strip(),flush=True);cases=int(re.search(r'PASS: (\d+)',output)[1]);(d/'host-result.txt').write_text(output,encoding='utf-8')
 stock=tomllib.loads((ROOT/'native/eot_native_boot_720p_stock.toml').read_text(encoding='utf-8'))
 for name,scale in [('720p_balanced',.75),('720p_camera_half',.5)]:
  c=tomllib.loads((ROOT/f'native/eot_native_boot_{name}.toml').read_text(encoding='utf-8'))
  assert {k for k in stock.keys()|c.keys() if stock.get(k)!=c.get(k)}=={'eot_switch_camera_scale'}
  assert c['eot_switch_camera_scale']==scale and c['eot_render_scale']==1.0
 if a.host_only:return
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';ed=elf.read_bytes();nd=nro.read_bytes()
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';obj=nm.replace('-nm.exe','-objdump.exe');syms=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,prefix in enumerate(('eot::nx::SecondaryCameraScale(','eot::gpu::GetGuestSurfaceWords(','eot::nx::InitRendererOptions(')):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [Tt] ('+re.escape(prefix)+r'[^\n]*)$',syms);assert m,prefix
  address,size=int(m[1],16),int(m[2],16);code=elf_range(ed,address,size);assert nd[address:address+size]==code
  asm=subprocess.check_output([obj,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True);(d/f'method-{i}.asm').write_text(asm,encoding='utf-8')
  if i==1:assert 'SecondaryCameraScale(' in asm
  linked.append({'name':m[3],'address':hex(address),'code_sha256':hashlib.sha256(code).hexdigest()})
 assert b'[nx_camera]' in nd
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'host_cases':cases,'linked_methods':linked,
  'surface_change':'one optional multiplier, default 1; all other source byte-identical to 0.4.16',
  'main_scene_shadow_standard_postprocess_scale_preserved':True,'profiles':'720p-balanced=.75, 720p-camera-half=.5; other fields identical to 720p-stock',
  'hardware_speedup':'unverified','image_quality_tradeoff':'secondary texture-camera images lower resolution in optional profiles; main stays 720p'}
 (ROOT/'out/reports/native-camera-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: exact NRO camera consumers and controlled profiles; GPU image/performance unverified')
if __name__=='__main__':main()
