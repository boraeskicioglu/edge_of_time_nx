"""Compile the real private EOT shader corpus with the separate deko3d chain."""
from pathlib import Path
import argparse, concurrent.futures, hashlib, json, os, re, time
from eot_deko_shader_bridge import ROOT, REF, DXC, CROSS, UAM, VAL, convert_one, sha

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--input',type=Path,nargs='+',required=True)
    ap.add_argument('--output',type=Path,default=ROOT/'out/deko-library')
    ap.add_argument('--jobs',type=int,default=4);ap.add_argument('--limit',type=int,default=0)
    ap.add_argument('--output-kind',type=int,choices=(0,1,2,3),default=0)
    a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    files={p.stem:p for folder in a.input for p in folder.glob('*.hlsl')}
    meta=(ROOT/'out/native/shader_cache_switch.cpp').read_text(encoding='utf-8')
    rows=re.findall(r'^  \{([^{}]+)\}',meta,re.M)
    masks={f'{int(v[0],0):016x}':int(v[5],0)&7 for row in rows if (v:=row.split(','))}
    expected=len(masks)
    if a.output_kind:
        base=json.loads((ROOT/'out/deko-library/library-report.json').read_text(encoding='utf-8'))
        wanted={h for h,r in base['results'].items() if a.output_kind==3 or r['stage']=='vert'}
        if set(files)!=wanted:raise ValueError('extra output HLSL coverage differs from base corpus')
        expected=len(wanted)
    inputs=sorted(files.items())[:a.limit or None]
    fingerprint=hashlib.sha256((''.join(sha(p) for p in [DXC,CROSS,UAM,VAL,
        ROOT/'tools/eot_deko_shader_bridge.py',REF/'tools/deko3d_glsl.py'])).encode()).hexdigest()
    def one(item):
        name, source=item; folder=a.output/name; receipt=folder/'report.json'
        try:
            if receipt.exists():
                r=json.loads(receipt.read_text(encoding='utf-8'))
                if r.get('toolchain')==fingerprint and r['source_sha256']==sha(source) and all(
                    (ROOT/v['file']).exists() and sha(ROOT/v['file'])==v['sha256'] for v in r['variants']):
                    return name,r,None
            text=source.read_text(encoding='utf-8')
            mask=masks[name]; specs=[n for n in range(8) if not n&~mask]
            stage='frag' if 'SV_Target' in text else 'vert'
            r=convert_one(source.resolve(),folder.resolve(),stage,specs)
            r['toolchain']=fingerprint
            receipt.write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
            return name,r,None
        except Exception as e:
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'failure.txt').write_text(str(e),encoding='utf-8')
            return name,None,str(e)[-1200:]
    started=time.monotonic();success={};failures={}
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as executor:
        for i,(name,r,error) in enumerate(executor.map(one,inputs),1):
            if error: failures[name]=error
            else: success[name]=r
            if i%100==0: print(f'{i}/{len(inputs)}: {len(success)} passed, {len(failures)} failed',flush=True)
    report={'toolchain':fingerprint,'inputs':len(inputs),'expected_corpus':expected,'output_kind':a.output_kind,
        'passed':len(success),'failed':len(failures),
        'variants':sum(len(r['variants']) for r in success.values()),
        'warnings':{h:[v['log'] for v in r['variants'] if v['log'].strip()] for h,r in success.items()
                    if any(v['log'].strip() for v in r['variants'])},
        'elapsed_seconds':round(time.monotonic()-started,2),'failures':failures,
        'results':{h:{'stage':r['stage'],'bindings':r['bindings'],
                     'variants':len(r['variants'])} for h,r in success.items()},
        'console_execution':False,'image_parity':False,'performance_measured':False}
    (a.output/'library-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('results','failures')},indent=2))
    raise SystemExit(bool(failures))

if __name__=='__main__':main()
