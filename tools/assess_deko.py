"""Reproducible deko shader-tool feasibility check; no game backend or FPS claim."""
from pathlib import Path
import hashlib,json,struct,subprocess
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 d=ROOT/'out/reports/deko-assessment-0.4.20';d.mkdir(parents=True,exist_ok=True)
 uam=Path('F:/msys2/opt/devkitpro/tools/bin/uam.exe');version=subprocess.check_output([str(uam),'--version'],text=True).strip()
 stages={'vert':'''#version 450 core
layout(location=0) out vec3 color;
void main(){vec2 p[3]=vec2[3](vec2(-.5,-.5),vec2(.5,-.5),vec2(0,.5));gl_Position=vec4(p[gl_VertexID],0,1);color=vec3(1,.5,.25);}
''','frag':'''#version 450 core
layout(location=0) in vec3 color;
layout(location=0) out vec4 result;
void main(){result=vec4(color,1);}
'''}
 compiled={}
 for stage,text in stages.items():
  p=d/('probe.'+stage);p.write_text(text,encoding='utf-8');out=d/(stage+'.dksh')
  run=subprocess.run([str(uam),'-s',stage,'-o',str(out),str(p)],text=True,capture_output=True);assert run.returncode==0,run.stderr
  data=out.read_bytes();magic,header,control,code,programs,count=struct.unpack_from('<6I',data)
  assert magic==0x48534b44 and header==24 and control%256==code%256==0 and len(data)==control+code and count==1
  compiled[stage]={'bytes':len(data),'sha256':sha(out),'DKSH_header_valid':True}
 # The existing renderer's raw guest-buffer access needs an ABI translation;
 # test the exact extension family rather than claiming SPIR-V is DKSH.
 p=d/'physical-pointer.vert';p.write_text('''#version 450 core
#extension GL_EXT_buffer_reference : require
layout(buffer_reference,std430) readonly buffer Data {vec4 value;};
void main(){gl_Position=vec4(0,0,0,1);}
''',encoding='utf-8')
 rejected=subprocess.run([str(uam),'-s','vert','-o',str(d/'physical-pointer.dksh'),str(p)],text=True,capture_output=True)
 (d/'physical-pointer-result.txt').write_text(rejected.stdout+rejected.stderr,encoding='utf-8')
 assert rejected.returncode!=0 and 'GL_EXT_buffer_reference' in rejected.stdout+rejected.stderr
 actual=[]
 for p in (ROOT/'out/reports/native-uniforms-0.4.15').glob('*.spv'):
  data=p.read_bytes();words=struct.unpack('<'+'I'*(len(data)//4),data);caps=[];index=5
  while index<len(words):
   length,opcode=words[index]>>16,words[index]&65535;assert length and index+length<=len(words)
   if opcode==17:caps.append(words[index+1])
   index+=length
  if 5347 in caps:actual.append({'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'PhysicalStorageBufferAddresses':True})
 assert actual,'actual current EOT physical buffer shader evidence missing'
 files=['sources/research/deko3d/README.md','sources/research/deko3d/Primer.md','sources/research/deko3d/source/dksh.h',
  'sources/research/uam/README.md','sources/research/uam/mesa-imported/glsl/standalone_scaffolding.cpp',
  'sources/mesa-switch/src/nouveau/vulkan/nvkmd/switch/nvkmd_switch_pdev.c','sources/mesa-switch/src/nouveau/vulkan/nvk_image.c',
  'native/graphics_libraries.cpp','native/renderer_options.cpp']
 commits={n:subprocess.check_output(['git','-C',str(ROOT/'sources/research'/n),'rev-parse','HEAD'],text=True).strip() for n in ('deko3d','uam')}
 report={'version':'0.4.20','research_revisions':commits,'installed_uam':version,'uam_binary_sha256':sha(uam),
  'files_sha256':{p:sha(ROOT/p) for p in files},'compiled_synthetic_probe_shaders':compiled,
  'physical_buffer_reference_probe_rejected':True,'native_deko_game_renderer_implemented':False,
  'actual_EOT_SPIRV_physical_address_examples':actual[:3],
  'current_backend':'Plume Vulkan / patched NVK, already includes compression and main-depth ZCULL support',
  'migration_work':['Plume device/buffer/image/command/fence/swapchain backend','EOT HLSL/SPIR-V to GLSL/DKSH offline compiler path',
   'physical-address guest-buffer accesses to supported bindings','separate texture/sampler heaps to deko handles','UBO/spec/geometry/depth/resolve parity'],
  'hardware_benchmark':'not performed; synthetic shader compilation is not a rendering or performance test',
  'guaranteed_20fps_or_2x_speedup':False}
 (ROOT/'out/reports/deko-assessment.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
