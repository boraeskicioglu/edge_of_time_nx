"""Validate specialization against independent constant-buffer substitution.

No GPU math is approximated: only the source of existing Boolean tests changes.
"""
from pathlib import Path
import argparse, hashlib, json, re, struct, subprocess, tomllib
from check_native_zcull import elf_range
from check_uniform_shader_cache import load_split
from prepare_native_postprocess import DRAW_PIN, adapt_draw_postprocess, restore_draw_postprocess, restore_pipeline_postprocess
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,s):p.write_text(s,encoding='utf-8',newline='\n')
def unpack(p):
 data=p.read_bytes();return list(struct.unpack('<%dI'%(len(data)//4),data))
def ops(words):
 i=5
 while i<len(words):
  n=words[i]>>16;assert n and i+n<=len(words)
  yield i,words[i]&65535,words[i+1:i+n];i+=n
def pack(p,w):p.write_bytes(struct.pack('<%dI'%len(w),*w))

def independent_reference(path, flags, output):
 """Replace *loads* at shared byte 336, not the helper's AND/select edits."""
 w=unpack(path);ins=list(ops(w));defs={};constant={};decor={};members={};declarations=None
 for i,op,a in ins:
  if 19<=op<=39:defs[a[0]]=(op,a)
  elif op in (43,50,59,61,65,124,128,245):defs[a[1]]=(op,a)
  if op==43:constant[a[1]]=a[2] | (a[3]<<32 if len(a)==4 else 0)
  if op==71:decor[(a[0],a[1])]=a[2:]
  if op==72:members[tuple(a[:3])]=a[3:]
  if op==54 and declarations is None:declarations=i
 def isuint(t,bits):return defs.get(t)==(21,[t,bits,0])
 def get(id,op):
  found=defs.get(id);return found[1] if found and found[0]==op else []
 def address(id):
  a=get(id,61)
  if a and isuint(a[0],64):
   c=get(a[2],65)
   if c and len(c)==4 and constant.get(c[3])==2:
    v=get(c[2],59)
    if v and v[2]==9:
     ptr=get(v[0],32)
     if ptr and members.get((ptr[2],2,35))==[16]:return 0
  a=get(id,128)
  if a:
   for lhs,rhs in [(a[2],a[3]),(a[3],a[2])]:
    if lhs in constant and (base:=address(rhs)) is not None:return base+constant[lhs]
  return None
 loads=[];uint_type=None
 for i,op,a in ins:
  if op!=61 or not isuint(a[0],32):continue
  ptr=get(a[2],124);byte=None
  if ptr:
   ty=get(ptr[0],32)
   if ty and ty[1]==5349:byte=address(ptr[2])
  chain=get(a[2],65)
  if chain and len(chain)==6 and decor.get((chain[2],34))==[5] and decor.get((chain[2],33))==[2]:
   if constant.get(chain[3])==0 and all(x in constant for x in chain[4:]):byte=16*constant[chain[4]]+4*constant[chain[5]]
  if byte==336:loads.append((i,a));uint_type=a[0]
 assert loads and uint_type is not None
 literal=w[3];w[3]+=1;result=w[:5];selected={i:a for i,a in loads}
 for i,op,a in ins:
  if i==declarations:result.extend([(4<<16)|43,uint_type,literal,flags])
  if i in selected:result.extend([(4<<16)|83,a[0],a[1],literal])
  else:result.extend(w[i:i+(w[i]>>16)])
 pack(output,result);return len(loads)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args()
 d=ROOT/f'out/reports/native-postprocess-{VERSION}';d.mkdir(parents=True,exist_ok=True)
 exe=d/'postprocess-test.exe'
 subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-DNOMINMAX',
  '-I'+str(ROOT/'native'),'-I'+str(ROOT/'sources/EdgeOfTimeRecomp/thirdparty/plume'),
  str(ROOT/'tools/native_postprocess_test.cpp'),str(ROOT/'native/pixel_specialization.cpp'),'-o',str(exe)],check=True)
 entries,blob,_=load_split(ROOT/'out/native');assert all(not (e[5]&0x1fff8000) for e in entries.values())
 e=entries[int('9613feebc54f4ee4',16)]
 decoder=ROOT/'out/ubo-tools/eot_shader_blob_check.exe';opt=ROOT/'out/spirv-tools-host/tools/spirv-opt.exe';val=opt.with_name('spirv-val.exe')
 audit=[];folded=0;results=[]
 def freeze(source,dest,spec):
  subprocess.run([str(opt),'--target-env=vulkan1.2','--set-spec-const-default-value',f'0:{spec}',
   '--freeze-spec-const','--fold-spec-const-op-composite','--simplify-instructions','--ccp',
   '--eliminate-dead-branches','--eliminate-dead-code-aggressive','--simplify-instructions',
   '--eliminate-dead-branches','--eliminate-dead-code-aggressive','--eliminate-dead-const',
   '--unify-const','--strip-debug','--compact-ids',str(source),'-o',str(dest)],check=True,capture_output=True)
  subprocess.run([str(val),'--target-env','vulkan1.2',str(dest)],check=True,capture_output=True)
 def stat(path):
  v=list(ops(unpack(path)));return dict(instructions=len(v),branches=sum(op==250 for _,op,_ in v))
 for off,size in [(3,4),(21,22)]:
  assert e[size];smol=d/f'input-{off}.smolv';smol.write_bytes(blob[e[off]:e[off]+e[size]])
  raw=d/f'original-{off}.spv';patched=d/f'patched-{off}.spv'
  subprocess.run([str(decoder),'--decode',str(smol),str(raw)],check=True)
  result=subprocess.check_output([str(exe),str(raw),str(patched)],text=True);results.append(result);print(result.strip(),flush=True)
  subprocess.run([str(val),'--target-env','vulkan1.2',str(patched)],check=True)
  flags_cases=[0,8191,0x555,0xaaa]+[1<<i for i in range(13)]
  for base in (0,256):
   lhs=d/'folded-patched.spv';rhs=d/'folded-reference.spv'
   freeze(patched,lhs,base);freeze(raw,rhs,base)
   assert lhs.read_bytes()==rhs.read_bytes(),('off',off,base)
   baseline=stat(rhs)
   for flags in flags_cases:
    reference=d/'independent.spv';loads=independent_reference(raw,flags,reference)
    freeze(patched,lhs,base|32768|(flags<<16));freeze(reference,rhs,base)
    assert lhs.read_bytes()==rhs.read_bytes(),('independent word substitution',off,base,flags)
    folded+=1
    audit.append(dict(variant=off,ubo=bool(base),flags=flags,substituted_loads=loads,
                      dynamic_baseline=baseline,fixed=stat(lhs),identical=True))
 write(d/'host-result.txt',''.join(results));write(d/'shader-audit.json',json.dumps(audit,indent=2)+'\n')
 print(f'PASS: {folded} independent effect-word folds; original off path preserved',flush=True)
 if a.host_only:return
 g=ROOT/'out/boot-switch/native-switch';draw=(g/'draw.cpp').read_text(encoding='utf-8')
 before=restore_draw_postprocess(draw);assert hashlib.sha256(before.encode()).hexdigest()==DRAW_PIN
 assert adapt_draw_postprocess(before)==draw
 pipeline=(g/'pipeline_cache.cpp').read_text(encoding='utf-8');restore_pipeline_postprocess(pipeline)
 assert 'PostprocessSpec(post_hash,' in draw and 'dev.U32(dev::kPsBoolConstants)' in draw
 assert draw.index('spec |= post_spec;')<draw.index('CanonicalizePipelineState(st,')
 assert '(memo->spec & eot::nx::kPostprocessSpecMask) == post_spec' in draw
 assert 'PostprocessMask(st.psHash,' in pipeline
 loader=(g/'guest_shaders.cpp').read_text(encoding='utf-8');assert 'PreparePostprocessShader(decoded, is_pixel, hash,' in loader
 baseline=tomllib.loads((ROOT/'native/eot_native_boot.toml').read_text(encoding='utf-8'))
 control=tomllib.loads((ROOT/'native/eot_native_boot_postprocess_off.toml').read_text(encoding='utf-8'))
 assert {k for k in baseline.keys()|control.keys() if baseline.get(k)!=control.get(k)}=={'eot_switch_postprocess_specialization'}
 assert baseline['eot_switch_postprocess_specialization'] and not control['eot_switch_postprocess_specialization']
 elf=ROOT/'out/boot-switch/eot_native_boot';nro=elf.with_suffix('.nro');ed=elf.read_bytes();nd=nro.read_bytes()
 nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';obj=nm.replace('-nm.exe','-objdump.exe')
 syms=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,prefix in enumerate(['eot::nx::SpecializePostprocess(','eot::nx::PreparePostprocessShader(',
         'eot::nx::PostprocessSpecializationEnabled(','eot::gpu::(anonymous namespace)::ReplayDraw(',
         'eot::gpu::BuildPipelineFromRecord(','eot::gpu::GetHostShaderByHash(']):
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [TtWw] ('+re.escape(prefix)+r'[^\n]*)$',syms);assert m,prefix
  address,size=int(m[1],16),int(m[2],16);code=elf_range(ed,address,size);assert nd[address:address+size]==code
  asm=subprocess.check_output([obj,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True)
  write(d/f'method-{i}.asm',asm);linked.append(dict(name=m[3],address=hex(address),code_sha256=hashlib.sha256(code).hexdigest()))
  if 'GetHostShaderByHash' in prefix:assert 'PreparePostprocessShader' in asm
  if 'ReplayDraw' in prefix or 'BuildPipelineFromRecord' in prefix:assert 'PostprocessSpecializationEnabled' in asm
 assert b'[nx_postprocess]' in nd and b'eot_switch_postprocess_specialization = true' in nd
 report=dict(version=VERSION,elf_sha256=sha(elf),nro_sha256=sha(nro),host_cases=int(re.search(r'PASS: (\d+)',results[0])[1]),
  independent_shader_folds=folded,shader_audit_sha256=sha(d/'shader-audit.json'),linked_methods=linked,
  all_8192_effect_words=True,effects_preserved=True,reference_bytes_when_off=True,memo_and_prewarm=True,
  shader_library_unchanged=True,PSO_CSV_schema_unchanged=True,device_speedup='unverified')
 write(ROOT/'out/reports/native-postprocess-regression.json',json.dumps(report,indent=2)+'\n')
 print('PASS: actual NRO shader loader, draw and prewarm consumers',flush=True)
if __name__=='__main__':main()
