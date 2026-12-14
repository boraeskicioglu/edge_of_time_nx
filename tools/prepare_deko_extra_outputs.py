"""Dump EOT's own Full/PositionOnly/Velocity HLSL; no guessed output fallback."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--kind',choices=('full','pos','vel'),required=True)
    ap.add_argument('--jobs',type=int,default=6);args=ap.parse_args()
    kind={'full':1,'pos':2,'vel':3}[args.kind]
    compiler=ROOT/'out/deko-output-tools/xenos/XenosRecomp/XenosRecomp.exe'
    common=ROOT/'sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/XenosRecomp/shader_common.h'
    dump=ROOT/f'out/deko-extra-hlsl/{args.kind}';dump.mkdir(parents=True,exist_ok=True)
    logs=[]
    for label in ('shader-containers','xex-shader-containers'):
        result=subprocess.run([str(compiler),str(ROOT/'out/native'/label),str(dump),str(common),
            '--hlsl-'+args.kind],capture_output=True,text=True)
        text=result.stdout+result.stderr;logs.append(text)
        (ROOT/f'out/deko-extra-{args.kind}-{label}.log').write_text(text,encoding='utf-8')
        if result.returncode or not re.search(r'dumped=\d+ failed=0\b',text):
            raise ValueError('HLSL output dump failed: '+args.kind+' '+label)
    base=json.loads((ROOT/'out/deko-library/library-report.json').read_text(encoding='utf-8'))
    wanted={h for h,r in base['results'].items() if kind==3 or r['stage']=='vert'}
    if {p.stem for p in dump.glob('*.hlsl')}!=set(base['results']):raise ValueError('HLSL dump hashes differ')
    selected=ROOT/f'out/deko-extra-input/{args.kind}';selected.mkdir(parents=True,exist_ok=True)
    if set(p.stem for p in selected.glob('*.hlsl'))-wanted:raise ValueError('unexpected selected shader')
    for h in wanted:
        data=(dump/(h+'.hlsl')).read_bytes();target=selected/(h+'.hlsl')
        if not target.exists() or target.read_bytes()!=data:target.write_bytes(data)
    output=ROOT/f'out/deko-extra-library/{args.kind}'
    env=dict(os.environ);env['PATH']='F:/msys2/mingw64/bin;'+env.get('PATH','');env['UAM_BANJO_FLAGS']='1471'
    result=subprocess.run([sys.executable,str(ROOT/'tools/check_deko_shader_library.py'),'--input',str(selected),
        '--output',str(output),'--output-kind',str(kind),'--jobs',str(args.jobs)],env=env)
    if result.returncode:raise ValueError('extra output shader compile failed')
    report=json.loads((output/'library-report.json').read_text(encoding='utf-8'))
    if report['passed']!=len(wanted) or report['warnings'] or report['failed']:raise ValueError('extra output proof incomplete')
    receipt={'output_kind':kind,'dumped':len(base['results']),'selected':len(wanted),
        'compiler_sha256':hashlib.sha256(compiler.read_bytes()).hexdigest(),'shader_report':report}
    (output/'output-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
