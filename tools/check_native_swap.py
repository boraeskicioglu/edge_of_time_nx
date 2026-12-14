"""Verify disc Swap side effects, exact maintenance caller, sampler policy and final NRO."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,struct,subprocess,tomllib
from check_native_zcull import method,elf_range
from prepare_native_swap import PIN
from prepare_native_sampler import PIN as SAMPLER_PIN,adapt_sampler
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host-only',action='store_true');a=ap.parse_args();g=ROOT/'out/boot-switch/native-switch';d=ROOT/f'out/reports/native-swap-{VERSION}';d.mkdir(parents=True,exist_ok=True)
 original=(ROOT/'sources/EdgeOfTimeRecomp/src/gpu/hooks/state.cpp').read_text(encoding='utf-8');assert hashlib.sha256(original.encode()).hexdigest()==PIN
 actual=(g/'state.cpp').read_text(encoding='utf-8');old=method(original,'extern "C" REX_FUNC(D3DDevice_Swap)');new=method(actual,'extern "C" REX_FUNC(D3DDevice_Swap)')
 assert 'PrepareNativeSwap(base, device, front, static_cast<u32>(ctx.lr))' in new and new.index('PrepareNativeSwap(')<new.index('Video::Present(')
 assert actual.replace('#include "swap_shadow.h"\n','').replace(new,old)==original,'State hooks changed beyond Swap'
 swap=json.loads((g/'swap-adapter.json').read_text());assert sha(g/'state.cpp')==swap['output_sha256']
 raw=(ROOT/'out/disc-audit/default_raw_image.bin').read_bytes();config=json.loads((ROOT/'config/native_disc_hooks.json').read_text(encoding='utf-8'));assert hashlib.sha256(raw).hexdigest()==config['disc_image_sha256']
 def words(start,end):return [(pc,struct.unpack_from('>I',raw,pc-0x82000000)[0]) for pc in range(start,end,4)]
 # Decode exact original instruction words, independently of the host policy.
 fragments=words(0x822352e8,0x82235304)+words(0x82235378,0x82235388)
 statements=[]
 for pc,w in fragments:
  op=w>>26;rt=(w>>21)&31;ra=(w>>16)&31;rb=(w>>11)&31;imm=w&65535;imm=imm-65536 if imm&32768 else imm
  if op==32:statement=f'R[{rt}]=be_read(memory.data()+R[{ra}]+({imm}));'
  elif op==36:statement=f'be_write(memory.data()+R[{ra}]+({imm}),R[{rt}]);'
  elif op==14:statement=f'R[{rt}]='+('0u' if ra==0 else f'R[{ra}]')+f'+({imm});'
  elif op==31 and ((w>>1)&1023)==444:statement=f'R[{ra}]=R[{rt}]|R[{rb}];'
  elif op==18:
   displacement=w&0x3fffffc;displacement=displacement-(1<<26) if displacement&(1<<25) else displacement
   assert (w&1) and pc+displacement==0x8233e4e0
   statement='std::memmove(memory.data()+R[3],memory.data()+R[4],R[5]);'
  else:raise ValueError('Unexpected original Swap instruction '+hex(pc))
  statements.append(f' // {pc:08X} {w:08X}\n '+statement)
 oracle='''static u32 be_read(const u8* p){return (u32(p[0])<<24)|(u32(p[1])<<16)|(u32(p[2])<<8)|p[3];}
static void be_write(u8* p,u32 v){p[0]=v>>24;p[1]=v>>16;p[2]=v>>8;p[3]=v;}
void OriginalSwapBookkeeping(std::vector<u8>& memory,u32 device,u32 front){u32 R[32]{};R[31]=device;R[28]=front;R[1]=0xf000;
'''+ '\n'.join(statements)+'\n}\n'
 (d/'actual-swap-oracle.inc').write_text(oracle,encoding='utf-8')
 caller=words(0x8223cb34,0x8223cb58)
 # Conditional device flag test -> SetState -> cached front -> original Swap.
 assert caller[-3][1]==0x389e3b80 and caller[-2][1]==0x7fc3f378 and caller[-1][0]==0x8223cb54
 w=caller[-1][1];disp=w&0x3fffffc;disp=disp-(1<<26) if disp&(1<<25) else disp;assert 0x8223cb54+disp==0x822352a0
 (d/'original-instructions.json').write_text(json.dumps({'swap_fragments':[(hex(pc),hex(w)) for pc,w in fragments],'timeout_caller':[(hex(pc),hex(w)) for pc,w in caller],'original_image_sha256':config['disc_image_sha256']},indent=2),encoding='utf-8')
 helper=(ROOT/'native/swap_shadow.cpp').read_text(encoding='utf-8');helper=re.sub(r'^#include[^\n]*\n','',helper,flags=re.M);(d/'actual-swap-helper.inc').write_text(helper,encoding='utf-8')
 textures=(g/'textures.cpp').read_text(encoding='utf-8');baseline=ROOT/'out/reports/native-boot-0.4.12/source_snapshot/out/boot-switch/native-switch/textures.cpp';assert sha(baseline)==SAMPLER_PIN and adapt_sampler(baseline.read_text(encoding='utf-8'))==textures
 decode=method(textures,'plume::RenderSamplerDesc DecodeSamplerFromFetch(');reference=method(baseline.read_text(encoding='utf-8'),'plume::RenderSamplerDesc DecodeSamplerFromFetch(').replace('DecodeSamplerFromFetch(','ReferenceDecodeSampler(',1)
 convert=method(textures,'plume::RenderTextureAddressMode ConvertClamp(');(d/'actual-sampler.inc').write_text(convert+'\n'+reference+'\n'+decode,encoding='utf-8')
 xenos=(ROOT/'sources/sa2-nx/sdk/include/rex/graphics/xenos.h').read_text(encoding='utf-8');enums=['DataDimension','ClampMode','TextureSign','TextureFilter','AnisoFilter','BorderColor','Endian','TextureFormat','ArbitraryFilter','FetchConstantType'];body=[]
 for e in enums:body.append(method(xenos,'enum class '+e+' : uint32_t')+';')
 body.append(method(xenos,'union alignas(uint32_t) xe_gpu_texture_fetch_t')+';');body.append('static_assert(sizeof(xe_gpu_texture_fetch_t)==24);');(d/'actual-texture-fetch.inc').write_text('\n'.join(body),encoding='utf-8')
 test=d/'native_swap_sampler_test.cpp';shutil.copy2(ROOT/'tools'/test.name,test);exe=test.with_suffix('.exe');subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-DNOMINMAX',*['-I'+str(p) for p in [ROOT/'native',ROOT/'sources/EdgeOfTimeRecomp/thirdparty/plume',d]],str(test),'-o',str(exe)],check=True)
 result=subprocess.check_output([str(exe)],text=True);assert 'PASS:' in result;(d/'host-result.txt').write_text(result,encoding='utf-8');print(result.strip(),flush=True)
 if a.host_only:return
 build=ROOT/'out/boot-switch';elf=build/'eot_native_boot';nro=build/'eot_native_boot.nro';ed=elf.read_bytes();nd=nro.read_bytes();nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe';objdump=nm.replace('-nm.exe','-objdump.exe');symbols=subprocess.check_output([nm,'-S','-C','--defined-only',str(elf)],text=True);linked=[]
 for i,name in enumerate(['sub_822352A0','eot::nx::PrepareNativeSwap(','eot::nx::AnisotropyCap(','eot::gpu::DecodeSamplerFromFetch(']):
  pattern=re.escape(name)+(r'[^\n]*' if name.endswith('(') else '')
  m=re.search(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [Tt] ('+pattern+r')$',symbols);assert m,name
  address,size=int(m[1],16),int(m[2],16);code=elf_range(ed,address,size);assert nd[address:address+size]==code
  asm=subprocess.check_output([objdump,'-d','--demangle',f'--start-address={address}',f'--stop-address={address+size}',str(elf)],text=True);(d/f'method-{i}.asm').write_text(asm,encoding='utf-8')
  if i==0:assert 'PrepareNativeSwap(' in asm and 'eot::gpu::Video::Present(' in asm
  if i==3:assert 'AnisotropyCap(' in asm
  linked.append({'name':m[3],'code_sha256':hashlib.sha256(code).hexdigest(),'address':hex(address)})
 for f in (ROOT/'native').glob('*.toml'):
  settings=tomllib.loads(f.read_text(encoding='utf-8'));assert settings['eot_switch_anisotropy_cap']==(16 if f.name.endswith('_af16.toml') else 4)
 report={'version':VERSION,'nro_sha256':sha(nro),'elf_sha256':sha(elf),'host_cases':int(re.search(r'PASS: (\d+)',result)[1]),'linked_methods':linked,'disc_image_sha256':config['disc_image_sha256'],'original_swap_fragments_count':len(fragments),'exact_timeout_caller':hex(0x8223cb58),'host_result':result.strip(),'sampler_reference_16_byte_semantics_preserved':True,'AF_default_cap':4,'AF_reference_cap':16,'hardware_black_frame_fix':'unverified','hardware_FPS_gain':'unverified'}
 (ROOT/'out/reports/native-swap-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print('PASS: exact NRO Swap hook, sampler consumer and original-disc instruction checks')
if __name__=='__main__':main()
