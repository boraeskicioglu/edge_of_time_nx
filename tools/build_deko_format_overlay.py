"""Precompile bounded output-format variants of hot EOT pixel shaders.

Renut's method: fold a draw-invariant choice before UAM, with a generic
fallback and exact keys. Only the two packedDec3 output-conversion bit tests
are changed. PixelOutputConstant's existing proven-float guard selects zero;
UINT32_MAX retains the original shared word. Never compile variants in play.
"""
from pathlib import Path
import concurrent.futures,hashlib,json,os,re,struct,subprocess
from build_deko_shader_archive import ROOT,payload,write_archive,fnv

MASK=re.compile(r'g_UboShared\.v\[24u\]\.w\s*&\s*(2147483648u|1073741824u)')
DECL='''
#ifndef SPIRV_CROSS_CONSTANT_ID_1
#define SPIRV_CROSS_CONSTANT_ID_1 4294967295u
#endif
const uint EotOutputFlags = SPIRV_CROSS_CONSTANT_ID_1;
'''
EARLY='''
#ifndef SPIRV_CROSS_CONSTANT_ID_2
#define SPIRV_CROSS_CONSTANT_ID_2 0u
#endif
#if SPIRV_CROSS_CONSTANT_ID_2 == 1u
layout(early_fragment_tests) in;
#endif
'''

def transform(source):
    if 'SPIRV_CROSS_CONSTANT_ID_1' in source or source.count('\nvoid main()')!=1:raise ValueError('unexpected specialization/main')
    text,count=MASK.subn(lambda m:f'(EotOutputFlags == 4294967295u ? g_UboShared.v[24u].w : EotOutputFlags) & {m[1]}',source)
    if not count:return source,0
    safe=not any(word in source for word in ('gl_FragDepth','gl_SampleMask','imageStore','atomic','buffer '))
    return text.replace('\nvoid main()',DECL+(EARLY if safe else '')+'\nvoid main()',1),count

def expanded(source,spec,output,early=0):
    defines=''
    if spec:defines+=f'#define SPIRV_CROSS_CONSTANT_ID_0 {spec}u\n'
    if output==0:defines+='#define SPIRV_CROSS_CONSTANT_ID_1 0u\n'
    if early:defines+='#define SPIRV_CROSS_CONSTANT_ID_2 1u\n'
    return source.replace('\n','\n'+defines,1)

def stats(code):
    magic,header,control,size,programs,count=struct.unpack_from('<6I',code)
    assert magic==0x48534b44 and count==1
    program=struct.unpack_from('<6I',code,programs)
    return {'code_bytes':size,'gprs':program[2],'scratch':program[5]}

def body(code):
    _,_,control,size,programs,_=struct.unpack_from('<6I',code)
    entry=struct.unpack_from('<I',code,programs+4)[0]
    return code[control+entry+0x50:control+size]

def compile_shader(source,output,env):
    glsl=output.with_suffix('.glsl');glsl.write_text(source,encoding='utf-8',newline='\n')
    run=subprocess.run([str(ROOT/'out/deko-tools/uam/uam.exe'),'-s','frag','-o',str(output),str(glsl)],env=env,capture_output=True,text=True)
    if run.returncode or run.stdout.strip() or run.stderr.strip():raise ValueError('UAM diagnostic '+run.stdout+run.stderr)
    code=output.read_bytes();assert code[:4]==b'DKSH';return code

def main():
    manifest_path=ROOT/'config/deko_observed_ps.json'
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    wanted=list(manifest['observed_ps'])
    source=ROOT/'out/reports/deko-game-device-003/originals/eot_native_deko_003.log'
    weights={}
    for m in re.finditer(r'\[nx_main_shader\] vs=[0-9a-f]+ ps=([0-9a-f]+) add=\w+ draws=(\d+)',source.read_text()):
        weights[m[1]]=weights.get(m[1],0)+int(m[2])
    dest=ROOT/'out/deko-format-overlay-v2';dest.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ);env['UAM_BANJO_FLAGS']='1471';env['PATH']='F:/msys2/mingw64/bin;'+env.get('PATH','')
    jobs=[]
    for output,library in [(0,ROOT/'out/deko-library'),(3,ROOT/'out/deko-extra-library/vel')]:
        for h in wanted:
            folder=library/h
            if not folder.exists():continue
            receipt=json.loads((folder/'report.json').read_text(encoding='utf-8'))
            if receipt['stage']!='frag':continue
            original=(folder/(h+'.glsl')).read_text(encoding='utf-8')
            transformed,sites=transform(original)
            if sites:jobs.append((h,output,folder,receipt,original,transformed,sites))
    def one(job):
        h,output,folder,receipt,original,source,sites=job
        target=dest/f'{h}-{output}';target.mkdir(exist_ok=True)
        records=[];rows=[];default=None
        early_available='SPIRV_CROSS_CONSTANT_ID_2' in source
        for variant in receipt['variants']:
            value=variant['spec'];assert value in (0,2)
            old=(ROOT/variant['file']).read_bytes()
            generic=compile_shader(expanded(source,value,0xffffffff),target/f'spec{value}-generic.dksh',env)
            if generic!=old:raise ValueError(f'generic shader changed executable code: {h}/{output}/{value}')
            fixed=compile_shader(expanded(source,value,0),target/f'spec{value}-linear.dksh',env)
            # Independent straight replacement of just the two tests, no new
            # specialization declaration or conditional expression in the reference.
            reference=MASK.sub('0u',original)
            if value:reference=reference.replace('\n',f'\n#define SPIRV_CROSS_CONSTANT_ID_0 {value}u\n',1)
            expected=compile_shader(reference,target/f'spec{value}-reference.dksh',env)
            if fixed!=expected:raise ValueError(f'fixed shader differs from independent zero-bit reference: {h}/{output}/{value}')
            if value==0:default=generic
            for kind,code in [(0xffffffff,generic),(0,fixed)]:
                if value or kind!=0xffffffff:
                    records.append(payload(1,4,fnv(expanded(source,value,kind).encode()),code))
                if early_available:
                    early=compile_shader(expanded(source,value,kind,1),target/f'spec{value}-{kind}-early.dksh',env)
                    if body(early)!=body(code) or stats(early)!=stats(code):raise ValueError('early depth changed shader body '+h)
                    if early==code:raise ValueError('early depth header was not enabled '+h)
                    records.append(payload(1,4,fnv(expanded(source,value,kind,1).encode()),early))
            rows.append({'spec':value,'generic':stats(generic),'linear':stats(fixed),'generic_byte_identical':True,'linear_reference_byte_identical':True})
        assert default
        blob=struct.pack('<4I',0x334b4442,4,len(source.encode()),len(default))+source.encode()+default
        record=payload(0,4,int(h,16),blob);record[0]['output']=output;records.append(record)
        result={'hash':h,'output':output,'sites':sites,'weight_draws':weights.get(h,0),'variants':rows,'early_depth':early_available,
            'early_instruction_body_byte_identical':early_available,'source_sha256':hashlib.sha256(source.encode()).hexdigest()}
        (target/'receipt.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        return records,len(source.encode()),len(rows)*(4 if early_available else 2),0,result
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:results=list(pool.map(one,jobs))
    archive=ROOT/'out/deko-format-shaders-v3.eotd'
    if archive.exists():archive.unlink()
    packed=write_archive(archive,[row[:4] for row in results])
    report={'result':'PASS','base_archive_unchanged':True,'manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'selected_hashes':wanted,'shader_outputs':[row[4] for row in results],'archive':packed,
        'source_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'hardware_validated':False}
    (dest/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'result':'PASS','shader_outputs':len(results),'archive':packed,'examples':report['shader_outputs'][:2]},indent=2))
if __name__=='__main__':main()
