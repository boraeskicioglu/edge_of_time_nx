"""Verify recovered original-disc callbacks and their linked static GameLogic mapping."""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,struct,subprocess,sys
from check_native_interface import read_elf_range
from audit_disc_callbacks import scan
ROOT=Path(__file__).resolve().parents[1]
VERSION='0.4.20'
LEAVES={0x88133C40:52,0x88133C50:56,0x88133C60:60}

def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def body(address):
 gen=ROOT/'out/disc-audit/generated/gamelogic'
 unit=json.loads((gen/'codegen.partition.json').read_text())['assignments'][f'{address:08X}']
 p=gen/f'eot_disc_audit_recomp.{unit}.cpp';s=p.read_text();start=s.index(f'DEFINE_REX_FUNC(sub_{address:08X})')
 return s[start:s.index('\n}',start)+2],p

def verify(elf,nm,nro=None):
 raw=subprocess.check_output([str(nm),'-S','--defined-only',str(elf)],text=True)
 symbols={};tables=[]
 for line in raw.splitlines():
  f=line.split()
  if len(f)!=4:continue
  addr,size,kind,name=f;row=(int(addr,16),int(size,16),kind)
  if name=='PPCFuncMappings' and kind=='d':tables.append(row)
  if name.startswith(('sub_88133C','__imp__sub_88133C')):symbols[name]=row
 if not all(f'sub_{a:08X}' in symbols for a in LEAVES):raise ValueError('Recovered callback code missing')
 data=elf.read_bytes();nd=nro.read_bytes() if nro else None
 found=[]
 for address,size,kind in tables:
  if size%16:continue
  pairs=dict(struct.iter_unpack('<QQ',read_elf_range(data,address,size)))
  if 0x880A0000 in pairs:found.append((address,size,pairs))
 if len(found)!=1:raise ValueError('Unique static GameLogic mapping missing')
 address,size,pairs=found[0]
 if len(pairs)-1!=8679:raise ValueError('Unexpected static GameLogic function count')
 if nd is not None and nd[address:address+size]!=read_elf_range(data,address,size):raise ValueError('NRO callback mapping differs')
 audited=[]
 for target in LEAVES:
  name=f'sub_{target:08X}';original=symbols.get('__imp__'+name);alias=symbols[name]
  if not original or alias[:2]!=original[:2] or original[2]!='t':raise ValueError('Original localized thunk/alias differs')
  if pairs.get(target)!=alias[0]:raise ValueError('Recovered callback absent from live GameLogic mapping')
  code=read_elf_range(data,alias[0],alias[1])
  if nd is not None and nd[alias[0]:alias[0]+alias[1]]!=code:raise ValueError('NRO callback differs from ELF')
  audited.append({'guest':hex(target),'slot':LEAVES[target],'host':hex(alias[0]),'bytes':alias[1],
   'aarch64_sha256':hashlib.sha256(code).hexdigest()})
 return {'static_gamelogic_functions':len(pairs)-1,'mapping_address':hex(address),'mapping_bytes':size,
  'callbacks':audited,'nro_code_and_mapping_match_elf':nd is not None}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--build',type=Path,default=ROOT/'out/boot-switch')
 ap.add_argument('--devkitpro',type=Path,default=Path('F:/msys2/opt/devkitpro'))
 ap.add_argument('--clang',type=Path,default=Path('C:/Program Files/LLVM/bin/clang++.exe'));a=ap.parse_args()
 nm=a.devkitpro/'devkitA64/bin'/('aarch64-none-elf-nm.exe' if os.name=='nt' else 'aarch64-none-elf-nm')
 objdump=nm.with_name(nm.name.replace('nm','objdump'))
 dest=ROOT/f'out/reports/native-callback-{VERSION}';dest.mkdir(parents=True,exist_ok=True)
 image=(ROOT/'out/disc-audit/gamelogic_image.bin').read_bytes();recovered=[];sources=[]
 gen=ROOT/'out/disc-audit/generated/gamelogic'
 init=(gen/'eot_disc_audit_init.cpp').read_text();register=(gen/'eot_disc_audit_register.cpp').read_text()
 for target,slot in LEAVES.items():
  source,p=body(target);ins=re.findall(r'^\t// (.+)$',source,re.M)
  words=(0x81630000,0x814B0000|slot,0x7D4903A6,0x4E800420)
  raw=image[target-0x88080000:target-0x88080000+16]
  if raw!=struct.pack('>4I',*words) or ins!=['lwz r11,0(r3)',f'lwz r10,{slot}(r11)','mtctr r10','bctr ']:
   raise ValueError('Recovered thunk no longer matches the original four instructions')
  if init.count(f'{{ 0x{target:08X}, sub_{target:08X} }}')!=1 or register.count(f'SetFunction(0x{target:08X}, sub_{target:08X})')!=1:
   raise ValueError('Generated callback registration missing')
  recovered.append({'guest':hex(target),'original_sha256':hashlib.sha256(raw).hexdigest(),
   'ppc_bytes':16,'instructions':ins,'source':p.relative_to(ROOT).as_posix()});sources.append(source)
 audit=scan()
 if audit['missing']:raise ValueError('Unregistered straight-line code-pointer store remains')
 ctor=[s for s in audit['stores'] if s['owner']=='0x881332d0']
 if {(s['store'],s['target']) for s in ctor}!={('0x8813334c','0x88133c60'),('0x8813335c','0x88133c40'),('0x8813336c','0x88133c50')}:
  raise ValueError('Original callback-construction proof changed')
 (dest/'disc-callback-pointer-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
 negative={}
 for ver in ('0.4.4','0.4.5'):
  old=ROOT/f'out/reports/native-boot-{ver}';receipt=json.loads((old/'native-boot-build.json').read_text())
  if sha(old/'eot_native_boot')!=receipt['elf_sha256']:raise ValueError('Historical crash executable changed')
  try:verify(old/'eot_native_boot',nm)
  except ValueError as err:
   if str(err)!='Recovered callback code missing':raise
   negative[ver]=True
  else:raise ValueError('Old callback-deficient executable accepted')
 elf,nro=a.build/'eot_native_boot',a.build/'eot_native_boot.nro';current=verify(elf,nm,nro)
 (dest/'generated-callbacks.inc').write_text('\n\n'.join(sources)+'\n',encoding='utf-8')
 pch=(gen/'eot_disc_audit_pch.h').read_text();start=pch.index('#if REX_PLATFORM_WIN32')
 (dest/'guest-memory-macros.inc').write_text(pch[start:pch.index('#define REX_MEMORY_SIZE',start)],encoding='utf-8')
 test=dest/'native_callback_test.cpp';shutil.copy2(ROOT/'tools/native_callback_test.cpp',test);exe=dest/'callback-test.exe'
 subprocess.run([str(a.clang),'-std=c++23','-O2','-ffp-contract=off','-fno-strict-aliasing',
  '-I'+str(ROOT/'sources/sa2-nx/sdk/include'),'-I'+str(ROOT/'sources/sa2-nx/sdk/thirdparty/simde'),str(test),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe)],text=True)
 if 'PASS: 9216 actual generated callback cases' not in output:raise ValueError('Callback ABI/dispatch regression failed')
 (dest/'host-result.txt').write_text(output,encoding='utf-8')
 for leaf in current['callbacks']:
  start=int(leaf['host'],16)
  asm=subprocess.check_output([str(objdump),'-d',f'--start-address={start}',f"--stop-address={start+leaf['bytes']}",str(elf)],text=True)
  (dest/f"{leaf['guest']}-aarch64.asm").write_text(asm,encoding='utf-8')
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'original_thunks':recovered,
  'current':current,'known_deficient_versions_rejected':negative,'constructor_callbacks':ctor,
  'code_pointer_stores_audited':len(audit['stores']),'missing_in_straight_line_audit':0,
  'audit_scope':audit['scope'],'host_cases':9216,'host_result':output.strip(),'hardware_result':'unverified'}
 (ROOT/'out/reports/native-callback-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(output.strip());print('PASS: both original callbacks registered in exact ELF/NRO; old 0.4.4/0.4.5 rejected')
if __name__=='__main__':main()