"""Copy one generated unit for deko only, preserving the original disc codegen.

The reported 82177DF4 fault dereferences a null slot in the deferred-object
compaction loop. A null slot has no object to retain or destroy: advance via
the original loop tail, allowing the original survivor resize and unlock.
This does not establish why the slot was null.
"""
from pathlib import Path
import argparse,hashlib,json
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'out/disc-audit/generated/default/eot_disc_audit_recomp.25.cpp'
SOURCE_SHA='f861c43acbd36b91cf4c541144b53a3a4a8ff502c37f052ad1fe2bf8f22492cc'

def prepare(output):
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('GC source pin changed')
    text=raw.decode('utf-8');a=text.index('DEFINE_REX_FUNC(sub_82177D80)');b=text.index('\n}',a)+2
    original=text[a:b]
    needle='\t// lhz r11,36(r31)\n\tctx.r11.u64 = REX_LOAD_U16(ctx.r31.u32 + 36);'
    guard='''\t// Compatibility: discard only an empty slot; retain original compaction/unlock.
\tif (ctx.r31.u32 == 0) {
\t\tEotGuestGcNullSlot(ctx.r10.u32, ctx.r26.u32 / 4, ctx.r24.u32, ctx.r29.u32);
\t\tgoto loc_82177ECC;
\t}
'''
    # Work with normalized newlines after pinning the exact original bytes.
    text=text.replace('\r\n','\n');a=text.index('DEFINE_REX_FUNC(sub_82177D80)');b=text.index('\n}',a)+2
    original=text[a:b]
    if original.count(needle)!=1:raise ValueError('GC guard site changed')
    patched=original.replace(needle,guard+needle)
    result='#include "guest_gc_compat.h"\n'+text[:a]+patched+text[b:]
    output.mkdir(parents=True,exist_ok=True)
    for name,value in [('eot_disc_audit_recomp.25.cpp',result),('gc_original.inc',original),('gc_patched.inc',patched)]:
        path=output/name
        if not path.exists() or path.read_text(encoding='utf-8')!=value:path.write_text(value,encoding='utf-8',newline='\n')
    receipt={'original_source_sha256':SOURCE_SHA,'original_function_sha256':hashlib.sha256(original.encode()).hexdigest(),
        'patched_function_sha256':hashlib.sha256(patched.encode()).hexdigest(),'only_changed_function':'sub_82177D80',
        'guard':'exact zero slot, original loop tail; no other invalid pointers swallowed','hardware_verified':False}
    (output/'gc_patch.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);args=ap.parse_args();prepare(args.output)
