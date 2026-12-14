"""Execute actual copied GC code with an uncommitted null page and original parity."""
from pathlib import Path
import hashlib,json,re,subprocess
from prepare_deko_guest_gc import ROOT,prepare

def main():
    dest=ROOT/'out/deko-archive-tools/gc-test';prepare(dest)
    gen=ROOT/'out/disc-audit/generated/default'
    pch=(gen/'eot_disc_audit_pch.h').read_text(encoding='utf-8');a=pch.index('#if REX_PLATFORM_WIN32')
    (dest/'guest-memory-macros.inc').write_text(pch[a:pch.index('#define REX_MEMORY_SIZE',a)],encoding='utf-8')
    exe=dest/'gc-test.exe'
    subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-ffp-contract=off','-fno-strict-aliasing',
        '-I'+str(ROOT/'sources/sa2-nx/sdk/include'),'-I'+str(ROOT/'sources/sa2-nx/sdk/thirdparty/simde'),
        '-I'+str(dest),str(ROOT/'tools/deko_guest_gc_test.cpp'),'-o',str(exe)],check=True)
    output=subprocess.check_output([str(exe)],text=True)
    match=re.search(r'PASS: (\d+) actual GC cases',output)
    if not match or int(match[1])<2500:raise ValueError('GC regression coverage failed')
    receipt={'result':'PASS','cases':int(match[1]),'output':output.strip(),'hardware_verified':False,
        'source_sha256':hashlib.sha256((ROOT/'tools/deko_guest_gc_test.cpp').read_bytes()).hexdigest(),
        'executable_sha256':hashlib.sha256(exe.read_bytes()).hexdigest()}
    (dest/'result.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');print(output.strip())
if __name__=='__main__':main()
