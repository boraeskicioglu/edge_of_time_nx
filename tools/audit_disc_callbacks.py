"""Conservative original-disc code-pointer stores, without a fixed look-back window.
Candidates are diagnostic evidence, never automatic function-discovery overrides.
"""
from pathlib import Path
import json, sys, bisect
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/sa2-nx/tools'))
from ppc_mini import Image, decode, text

def scan(module="gamelogic"):
    if module == "gamelogic": filename,base,low,high="gamelogic_image.bin",0x88080000,0x880A0000,0x883B7D44
    elif module == "default": filename,base,low,high="default_raw_image.bin",0x82000000,0x82080000,0x8238E4EC
    else: raise ValueError("Unknown guest module")
    image=Image(ROOT/("out/disc-audit/"+filename),base)
    gen=ROOT/("out/disc-audit/generated/"+module)
    starts=sorted(int(a,16) for a in json.loads((gen/'codegen.partition.json').read_text())['assignments'])
    known=set(starts); regs={}; stores=[]
    for pc in range(low,high,4):
        if pc in known: regs.clear()
        i=decode(image.word(pc),pc); value=None; dest=None
        if i.op in ('li','lis'): dest=i.rt; value=i.imm
        elif i.op in ('addi','addis') and i.ra in regs: dest=i.rt; value=regs[i.ra]+i.imm
        elif i.op in ('ori','oris') and i.rt in regs: dest=i.ra; value=regs[i.rt] | (i.imm << (16 if i.op=='oris' else 0))
        elif i.op=='mr' and i.rt in regs: dest=i.ra; value=regs[i.rt]
        elif i.op=='st' and image.word(pc)>>26==36 and i.rt in regs:
            target=regs[i.rt]
            if low<=target<high and not target%4:
                owner=starts[bisect.bisect_right(starts,pc)-1]
                before=decode(image.word(target-4),target-4)
                stores.append({'store':hex(pc),'owner':hex(owner),'target':hex(target),
                    'instruction':text(i),'registered':target in known,
                    'preceding_terminal':before.unconditional,'before':text(before),
                    'first':text(decode(image.word(target),target))})
        for reg in i.writes: regs.pop(reg,None)
        if dest is not None: regs[dest]=value & 0xffffffff
        if i.op in ('b','bc','bclr','bcctr','?','op19'): regs.clear()
    return {'scope':'straight-line constants; branches/calls/unknown opcodes invalidate; no completeness claim',
        'stores':stores,'missing':[s for s in stores if not s['registered']]}

if __name__=='__main__':
    report=scan(); out=ROOT/'out/reports/disc-callback-pointer-audit.json'
    out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f"Audited {len(report['stores'])} code-pointer stores; {len(report['missing'])} unregistered candidates")
    print(json.dumps(report['missing'],indent=2))