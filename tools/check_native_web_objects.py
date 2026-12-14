"""Verify original-disc object callbacks, complete interface and exact ELF/NRO registration."""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,struct,subprocess,sys
from check_native_interface import body,read_elf_range
from audit_disc_callbacks import scan
ROOT=Path(__file__).resolve().parents[1];VERSION='0.4.20'
LEAVES={0x820D79E8:(176,'a3f900f37b57cb6c7759df3794d981d50878fe116991c5b81d103475b5e7c686'),
        0x820D83B0:(96,'e65f96d03d94ca9fdd9d07aa6abd5c7b73ebc11c80916a9a21165fd924f64fb0')}

def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def interface_entries():
 source,_=body(0x820D8440);regs={};stack={};entries=[]
 for ins in re.findall(r'^\t// (.+)$',source,re.M):
  m=re.fullmatch(r'lis r(\d+),(-?\d+)',ins)
  if m:regs[int(m[1])]=(int(m[2])<<16)&0xffffffff;continue
  m=re.fullmatch(r'addi r(\d+),r(\d+),(-?\d+)',ins)
  if m:
   d,a,v=map(int,m.groups());regs[d]=(regs[a]+v)&0xffffffff;continue
  m=re.fullmatch(r'stw r(\d+),(-?\d+)\(r([13])\)',ins)
  if m:
   d,o,a=map(int,m.groups())
   if a==1:stack[o]=regs[d]
   else:entries.append((o,regs[d]))
   continue
  m=re.fullmatch(r'lwz r(\d+),(-?\d+)\(r1\)',ins)
  if m:regs[int(m[1])]=stack[int(m[2])];continue
  if ins not in ('mflr r12','bl 0x8233e430','b 0x8233e480'):
   raise ValueError('Unmodelled instruction in object-interface audit: '+ins)
 if len(entries)!=28 or {o for o,_ in entries}!=set(range(4,116,4)) or (88,0x820D79E8) not in entries or (112,0x820D83B0) not in entries:
  raise ValueError('Original 28-entry object interface changed')
 return sorted(entries)

def verify(elf,nm,nro=None):
 raw=subprocess.check_output([str(nm),'-S','--defined-only',str(elf)],text=True);symbols={}
 for line in raw.splitlines():
  f=line.split()
  if len(f)==4 and f[2].isupper():symbols[f[3]]=(int(f[0],16),int(f[1],16),f[2])
 if not all('sub_'+format(a,'08X') in symbols for a in LEAVES):raise ValueError('Recovered object callbacks missing')
 mapping=symbols['PPCFuncMappings'];data=elf.read_bytes();pairs=dict(struct.iter_unpack('<QQ',read_elf_range(data,mapping[0],mapping[1])))
 nd=nro.read_bytes() if nro else None;audited=[]
 if nd is not None and nd[mapping[0]:mapping[0]+mapping[1]]!=read_elf_range(data,mapping[0],mapping[1]):raise ValueError('Object NRO mapping differs from ELF')
 for offset,target in interface_entries():
  alias=symbols.get(f'sub_{target:08X}')
  if not alias or pairs.get(target)!=alias[0]:raise ValueError(f'Object slot +{offset} / {target:08X} unregistered')
  audited.append({'object_offset':offset,'table_offset':offset-4,'guest':hex(target),'host':hex(alias[0])})
 recovered=[]
 for target in LEAVES:
  alias=symbols[f'sub_{target:08X}'];original=symbols.get(f'__imp__sub_{target:08X}')
  if not original or alias[:2]!=original[:2] or original[2]!='T' or alias[2]!='W':raise ValueError('Object original alias differs')
  code=read_elf_range(data,alias[0],alias[1])
  if nd is not None and nd[alias[0]:alias[0]+alias[1]]!=code:raise ValueError('Recovered object code differs in NRO')
  recovered.append({'guest':hex(target),'host':hex(alias[0]),'bytes':alias[1],'aarch64_sha256':hashlib.sha256(code).hexdigest()})
 return {'interface_slots':audited,'main_registered_functions':len(pairs)-1,'recovered':recovered,'nro_code_and_mapping_match_elf':nro is not None}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--build',type=Path,default=ROOT/'out/boot-switch')
 ap.add_argument('--devkitpro',type=Path,default=Path('F:/msys2/opt/devkitpro'));ap.add_argument('--clang',type=Path,default=Path('C:/Program Files/LLVM/bin/clang++.exe'));args=ap.parse_args()
 nm=args.devkitpro/'devkitA64/bin'/('aarch64-none-elf-nm.exe' if os.name=='nt' else 'aarch64-none-elf-nm')
 dest=ROOT/f'out/reports/native-web-objects-{VERSION}';dest.mkdir(parents=True,exist_ok=True)
 image=(ROOT/'out/disc-audit/default_raw_image.bin').read_bytes();gen=ROOT/'out/disc-audit/generated/default';sources=[];evidence=[]
 init=(gen/'eot_disc_audit_init.cpp').read_text(encoding='utf-8');register=(gen/'eot_disc_audit_register.cpp').read_text(encoding='utf-8')
 for target,(size,digest) in LEAVES.items():
  source,path=body(target);raw=image[target-0x82000000:target-0x82000000+size]
  if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Original object callback bytes changed')
  if len(re.findall(r'^\t// ',source,re.M))!=size//4:raise ValueError('Incomplete object callback')
  if struct.unpack_from('>I',image,target-0x82000000-4)[0]!=0x4e800420:raise ValueError('Object entry preceding terminal changed')
  if init.count(f'{{ 0x{target:08X}, sub_{target:08X} }}')!=1 or register.count(f'SetFunction(0x{target:08X}, sub_{target:08X})')!=1:raise ValueError('Object source registration absent')
  evidence.append({'guest':hex(target),'original_bytes':size,'original_sha256':digest,'generated_source':path.relative_to(ROOT).as_posix()});sources.append(source)
 ctor,_=body(0x820D8440);sources.append(ctor)
 (dest/'generated-object-functions.inc').write_text('\n\n'.join(sources)+'\n',encoding='utf-8')
 entries=interface_entries()
 audit=scan("default");nonstack=[e for e in audit["missing"] if not e["instruction"].endswith("(r1)")]
 if nonstack:raise ValueError("Unregistered non-stack Default code-pointer candidates remain")
 (dest/"default-code-pointer-audit.json").write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")
 (dest/'expected-object-interface.inc').write_text('static const std::pair<uint32_t,uint32_t> objectEntries[] = {\n'+''.join(f'  {{{o}u,0x{a:08X}u}},\n' for o,a in entries)+'};\n',encoding='utf-8')
 pch=(gen/'eot_disc_audit_pch.h').read_text(encoding='utf-8');start=pch.index('#if REX_PLATFORM_WIN32')
 (dest/'guest-memory-macros.inc').write_text(pch[start:pch.index('#define REX_MEMORY_SIZE',start)],encoding='utf-8')
 test=dest/'native_web_object_test.cpp';shutil.copy2(ROOT/'tools/native_web_object_test.cpp',test);exe=dest/'web-object-test.exe'
 subprocess.run([str(args.clang),'-std=c++23','-O2','-ffp-contract=off','-fno-strict-aliasing','-I'+str(ROOT/'sources/sa2-nx/sdk/include'),'-I'+str(ROOT/'sources/sa2-nx/sdk/thirdparty/simde'),str(test),'-o',str(exe)],check=True)
 output=subprocess.check_output([str(exe)],text=True);match=re.search(r'PASS: (\d+) actual generated object cases',output)
 if not match or int(match[1])<16000:raise ValueError('Original object semantics failed')
 (dest/'host-result.txt').write_text(output,encoding='utf-8')
 old=ROOT/'out/reports/native-boot-0.4.7';receipt=json.loads((old/'native-boot-build.json').read_text(encoding='utf-8'))
 if sha(old/'eot_native_boot')!=receipt['elf_sha256']:raise ValueError('Old crash ELF changed')
 try:verify(old/'eot_native_boot',nm)
 except ValueError as err:
  if str(err)!='Recovered object callbacks missing':raise
 else:raise ValueError('Known web-lift crash 0.4.7 was accepted')
 elf,nro=args.build/'eot_native_boot',args.build/'eot_native_boot.nro';current=verify(elf,nm,nro)
 objdump=nm.with_name(nm.name.replace('nm','objdump'))
 for entry in current['recovered']:
  start=int(entry['host'],16);asm=subprocess.check_output([str(objdump),'-d',f'--start-address={start}',f"--stop-address={start+entry['bytes']}",str(elf)],text=True)
  (dest/f"{entry['guest']}-aarch64.asm").write_text(asm,encoding='utf-8')
 report={'version':VERSION,'elf_sha256':sha(elf),'nro_sha256':sha(nro),'original_functions':evidence,'current':current,'known_crashing_0_4_7_rejected':True,'host_cases':int(match[1]),'straight_line_code_pointer_stores':len(audit['stores']),'unregistered_nonstack_candidates':len(nonstack),'audit_scope':audit['scope'],'host_result':output.strip(),'test_source_sha256':sha(ROOT/'tools/native_web_object_test.cpp'),'hardware_result':'unverified'}
 (ROOT/'out/reports/native-web-objects-regression.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(output.strip());print('PASS: original 28-slot interface registered; known web-lift crash 0.4.7 rejected')
if __name__=='__main__':main()
