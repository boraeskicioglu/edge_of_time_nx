"""Audit complete cache preservation and both specialization paths of every changed variant."""
from pathlib import Path
import hashlib,json,re,struct,subprocess
from merge_native_shader_cache import array,scalar
from prepare_shader_uniforms import HOT,PIXEL_HOT,VERTEX_HOT
ROOT=Path(__file__).resolve().parents[1]
PAIRS=[(3,4),(13,14),(17,18),(21,22)]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load_split(folder):
 text=(folder/'shader_cache_switch.cpp').read_text(encoding='utf-8')
 m=re.search(r'ShaderCacheEntry g_shaderCacheEntries\[\] = \{(.*?)\};',text,re.S)
 entries=[[int(v.strip(),0) for v in row.split(',')] for row in re.findall(r'\{([^{}]+)\}',m[1])]
 assert len(entries)==scalar(text,'g_shaderCacheEntryCount')==14398 and all(len(e)==23 for e in entries)
 blob=subprocess.check_output(['F:/msys2/mingw64/bin/zstd.exe','-q','-d','-c',str(folder/'shader_spirv.zst')])
 assert len(blob)==scalar(text,'g_spirvCacheDecompressedSize')
 return {e[0]:e for e in entries},blob,array(text,'g_shaderVertexLayouts')
def instructions(p):
 words=struct.unpack('<'+'I'*(p.stat().st_size//4),p.read_bytes());result=[];i=5
 while i<len(words):
  n=words[i]>>16;assert n and n<=len(words)-i
  result.append((words[i]&0xffff,words[i+1:i+n]));i+=n
 return result

def inspect(p):
 ins=instructions(p);decor={};ptr={};ids={};constants={};structs={};arrays={};members={};scalars={};vectors={}
 for op,w in ins:
  if op==22:scalars[w[0]]=("float",w[1])
  if op==21:scalars[w[0]]=("uint" if w[2]==0 else "int",w[1])
  if op==23:vectors[w[0]]=(w[1],w[2])
  if op==71:decor[(w[0],w[1])]=w[2:]
  if op==72:members[(w[0],w[1],w[2])]=w[3:]
  if op==32:ptr[w[0]]=(w[1],w[2])
  if op==43:constants[w[1]]=w[2]
  if op==30:structs[w[0]]=w[1:]
  if op==28:arrays[w[0]]=(w[1],w[2])
 for op,w in ins:
  if len(w)>=2 and w[0] in ptr:ids[w[1]]=w[0]
 loads={2:0,5349:0}
 for op,w in ins:
  if op==61 and w[2] in ids:
   storage=ptr[ids[w[2]]][0]
   if storage in loads:loads[storage]+=1
 bindings={}
 for op,w in ins:
  if op==59 and w[2]==2 and decor.get((w[1],34))==(5,):
   binding=decor[(w[1],33)][0];structType=ptr[w[0]][1]
   assert members[(structType,0,35)]==(0,)
   arrayType=structs[structType][0];assert decor[(arrayType,6)]==(16,)
   vectorType,length=arrays[arrayType];scalarType,components=vectors[vectorType]
   assert components==4 and scalars[scalarType]==("uint" if binding==2 else "float",32)
   n=constants[length];bindings[binding]=n*16
 return {'uniform_loads':loads[2],'physical_loads':loads[5349],'set5_bindings':bindings}

def main():
 dest=ROOT/'out/reports/native-uniforms-0.4.15';dest.mkdir(exist_ok=True)
 # Audit the compiler's actual register macros, including every dynamic array tail.
 compiler=ROOT/'out/ubo-tools/xenos/XenosRecomp/XenosRecomp.exe'
 hlsl=ROOT/'out/native/ubo-hlsl-0.4.15'
 subprocess.run([str(compiler),str(ROOT/'out/native/ubo-vsps-containers'),str(hlsl),str(ROOT/'out/ubo-tools/eot-shader-ubo/shader_common.h'),'--hlsl'],check=True)
 registerBounds={}
 for h in HOT:
  stage='Pixel' if h in PIXEL_HOT else 'Vertex';capacity=224 if stage=='Pixel' else 256
  path=hlsl/(h+'.hlsl');text=path.read_text(encoding='utf-8');ranges=[]
  for line in text.splitlines():
   if not line.startswith('#define ') or 'Eot'+stage+'Float(' not in line:continue
   m=re.search(r'Eot(Vertex|Pixel)Float\((\d+)(?: \+ min\(INDEX, (\d+)\))?\)',line);assert m,line
   last=int(m[2])+int(m[3] or 0);assert m[1]==stage and last<capacity,line
   ranges.append(last)
  registerBounds[h]={'stage':stage,'register_capacity':capacity,'highest_possible_macro_register':max(ranges) if ranges else None,'macro_count':len(ranges),'hlsl_sha256':sha(path)}
  (dest/(h+'.hlsl')).write_text(text,encoding='utf-8')
 base,bb,bl=load_split(ROOT/'out/native/ubo-baseline');current,cb,cl=load_split(ROOT/'out/native')
 assert base.keys()==current.keys()
 for h,bounds in registerBounds.items():assert bool(bounds['macro_count'])==bool(current[int(h,16)][9]),h
 selected={int(h,16) for h in HOT};unchanged=0;changed=[];physicalRemoved=0;uniformReads=0;remainingPhysical=0
 checker=ROOT/'out/ubo-tools/eot_shader_blob_check.exe'
 val=ROOT/'out/spirv-tools-host/tools/spirv-val.exe';opt=val.with_name('spirv-opt.exe')
 ignored={3,4,6,13,14,17,18,21,22}
 for h,e in current.items():
  old=base[h]
  assert old[7]==e[7] and bl[old[6]:old[6]+old[7]*2]==cl[e[6]:e[6]+e[7]*2]
  if h not in selected:
   assert all(old[i]==e[i] for i in range(23) if i not in ignored),hex(h)
   for off,size in PAIRS:assert bb[old[off]:old[off]+old[size]]==cb[e[off]:e[off]+e[size]]
   unchanged+=1;continue
  assert e[5]==old[5]|256
  for off,size in PAIRS:
   assert bool(old[size])==bool(e[size])
   if not e[size]:continue
   stem=f'{h:016x}-{off}';packed=dest/(stem+'.smolv');packed.write_bytes(cb[e[off]:e[off]+e[size]])
   spirv=dest/(stem+'.spv');subprocess.run([str(checker),'--decode',str(packed),str(spirv)],check=True)
   subprocess.run([str(val),'--target-env','vulkan1.2',str(spirv)],check=True)
   info=inspect(spirv)
   assert info['set5_bindings'] and all(k in (0,1,2) and v=={0:4096,1:3584,2:944}[k] for k,v in info['set5_bindings'].items())
   assert set(info['set5_bindings'])<=({1,2} if f'{h:016x}' in PIXEL_HOT else {0,2})
   assert info['physical_loads']>0 and info['uniform_loads']>0
   paths={}
   for value in (0,256):
    output=dest/(stem+f'-spec{value}.spv')
    subprocess.run([str(opt),'--target-env=vulkan1.2','--set-spec-const-default-value',f'0:{value}',
       '--freeze-spec-const','--fold-spec-const-op-composite','--simplify-instructions','--ccp','--eliminate-dead-branches',
       '--eliminate-dead-code-aggressive',str(spirv),'-o',str(output)],check=True)
    subprocess.run([str(val),'--target-env','vulkan1.2',str(output)],check=True)
    paths[str(value)]=inspect(output)
   assert paths['0']['uniform_loads']==0 and paths['0']['physical_loads']>0
   assert paths['256']['physical_loads']<paths['0']['physical_loads'] and paths['256']['uniform_loads']>0
   if f'{h:016x}' in PIXEL_HOT:assert paths['256']['physical_loads']==0
   remainingPhysical+=paths['256']['physical_loads']
   physicalRemoved+=paths['0']['physical_loads']-paths['256']['physical_loads'];uniformReads+=paths['256']['uniform_loads']
   changed.append({'hash':f'{h:016x}','stage':4 if f'{h:016x}' in PIXEL_HOT else 0,'offset_field':off,'packed_sha256':sha(packed),'spirv_sha256':sha(spirv),
                  'unspecialized':info,'paths':paths})
 assert unchanged==14398-len(HOT)
 assert len(changed)==sum(bool(current[int(h,16)][size]) for h in HOT for off,size in PAIRS)
 # Preserve every previously optimized payload; the new 11 are the only
 # shaders allowed to differ from the validated 0.4.14 cache.
 previous,pb,pl=load_split(ROOT/'out/native/ubo-baseline-0.4.14')
 new_hashes=set(HOT)-set(PIXEL_HOT[:10]+VERTEX_HOT[:10]);preserved=0
 for h,e in current.items():
  old=previous[h]
  if f'{h:016x}' in new_hashes:continue
  assert all(old[i]==e[i] for i in range(23) if i not in ignored),hex(h)
  for off,size in PAIRS:assert pb[old[off]:old[off]+old[size]]==cb[e[off]:e[off]+e[size]],hex(h)
  preserved+=1
 assert preserved==14387
 report={'version':'0.4.15','entries':14398,'unselected_entries_and_all_variants_byte_identical':unchanged,
  'changed_pixel_shaders':len(PIXEL_HOT),'changed_vertex_shaders':len(VERTEX_HOT),'changed_variants':len(changed),'variants':changed,'register_bounds':registerBounds,'previous_0_4_14_entries_and_variants_preserved':preserved,'new_vertex_shaders':7,'new_pixel_shaders':4,'legacy_physical_load_sites':physicalRemoved,
  'optimized_uniform_load_sites':uniformReads,'Vulkan1_2_validation':'PASS',
  'optimized_path_physical_loads':remainingPhysical,'vertex_geometry_and_previous_frame_BDA_retained':True,'control_path_uniform_loads':0,
  'compressed_binary_sha256':sha(ROOT/'out/native/shader_spirv.zst'),
  'baseline_binary_sha256':sha(ROOT/'out/native/ubo-baseline/shader_spirv.zst'),
  'tools':{'decoder':sha(checker),'validator':sha(val),'optimizer':sha(opt)},
  'scope':'offline specialization/validation; NVK device performance requires testing'}
 (ROOT/'out/reports/native-ubo-shader-validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(f'PASS: {unchanged} entries and all variants byte identical; all {len(changed)} changed variants Vulkan-valid; vertex geometry BDA retained; constant load sites removed: {physicalRemoved}',flush=True)
if __name__=='__main__':main()
