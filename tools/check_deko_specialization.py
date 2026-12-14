"""Corpus/key audit plus real UAM byte parity for discarded ID-0 bits."""
from pathlib import Path
import hashlib,json,os,re,struct,subprocess,zlib
from build_deko_shader_archive import ROOT,HEADER,ENTRY,fnv

def main():
    dest=ROOT/'out/deko-archive-tools';meta=(ROOT/'out/native/shader_cache_switch.cpp').read_text(encoding='utf-8')
    rows=re.findall(r'^  \{([^{}]+)\}',meta,re.M)
    masks={int(v[0],0):int(v[5],0)&7 for row in rows if (v:=row.split(','))}
    csv=dest/'spec-masks.txt';csv.write_text(''.join(f'{h:016x} {m:x}\n' for h,m in sorted(masks.items())),encoding='ascii')
    env=dict(os.environ);env['PATH']='F:/msys2/mingw64/bin;'+env.get('PATH','');env['UAM_BANJO_FLAGS']='1471'
    archive=ROOT/'out/deko-game-shaders.eotd'
    output=subprocess.check_output([str(dest/'specialization_test.exe'),str(archive),str(csv)],env=env,text=True)
    print(output.strip(),flush=True)
    with archive.open('rb') as f:
        header=HEADER.unpack(f.read(64));entries=[ENTRY.unpack(f.read(48)) for _ in range(header[3])]
        cache={e[2]:e for e in entries if e[0]==1}
        def load(e):
            f.seek(e[5]);return zlib.decompress(f.read(e[6]))
        # Include both stages and every nontrivial used mask available in corpus.
        samples={};groups={}
        for entry in entries:
            if entry[0]!=0:continue
            mask=masks[entry[2]];group=(entry[1],mask)
            if mask in (0,7) or groups.get(group,0)>=2:continue
            blob=load(entry);_,stage,size,_=struct.unpack_from('<4I',blob)
            source=blob[16:16+size]
            if b'const uint g_SpecConstants =' not in source:continue
            canonical=7&mask
            canonical_source=source.replace(b'\n',f'\n#define SPIRV_CROSS_CONSTANT_ID_0 {canonical}u\n'.encode(),1)
            expected=load(cache[fnv(canonical_source)])
            raw=source.replace(b'\n',b'\n#define SPIRV_CROSS_CONSTANT_ID_0 7u\n',1)
            stem=f'parity-{stage}-{mask}-{entry[2]:016x}-{entry[3]}'
            glsl=dest/(stem+'.glsl');dksh=dest/(stem+'.dksh');glsl.write_bytes(raw)
            run=subprocess.run([str(ROOT/'out/deko-tools/uam/uam.exe'),'-s','frag' if stage==4 else 'vert','-o',str(dksh),str(glsl)],capture_output=True,text=True,env=env)
            if run.returncode or run.stdout.strip() or run.stderr.strip():raise ValueError('UAM diagnostic: '+run.stdout+run.stderr)
            if dksh.read_bytes()!=expected:raise ValueError('mask changed executable code '+stem)
            ordinal=groups.get(group,0);groups[group]=ordinal+1
            samples[(*group,ordinal)]={'shader':f'{entry[2]:016x}','stage':stage,'output':entry[3],'requested':7,'canonical':canonical,'sha256':hashlib.sha256(expected).hexdigest()}
    if len(samples)<4 or {v['stage'] for v in samples.values()}!={0,4}:raise ValueError('insufficient real compiler parity samples')
    result={'result':'PASS','corpus':output.strip(),'uam_byte_identical_samples':list(samples.values()),
        'archive_sha256':hashlib.file_digest(archive.open('rb'),'sha256').hexdigest(),'hardware_verified':False}
    (dest/'specialization-result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(f'PASS: {len(samples)} real UAM compilations with unused bits produce byte-identical packaged DKSH')
if __name__=='__main__':main()
