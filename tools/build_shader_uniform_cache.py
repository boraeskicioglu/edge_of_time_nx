"""Patch the profiled vertex/pixel shaders into the complete, validated disc cache."""
from pathlib import Path
import argparse,json,hashlib,shutil,subprocess
from merge_native_shader_cache import merge
from prepare_shader_uniforms import HOT,PIXEL_HOT,VERTEX_HOT
ROOT=Path(__file__).resolve().parents[1]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--recompile',action='store_true');args=ap.parse_args()
    base=ROOT/'out/native/ubo-baseline/shader_cache.cpp'
    old=json.loads((base.parent/'native-shader-merged.json').read_text(encoding='utf-8'))
    assert hashlib.sha256(base.read_bytes()).hexdigest()==old['cache_sha256']
    if args.recompile:
        checker=ROOT/'out/ubo-tools/eot_shader_blob_check.exe'
        rows=json.loads(subprocess.check_output([str(checker),'--list-inputs',str(ROOT/'out/native/shader-containers'),str(ROOT/'out/native/xex-shader-containers')],text=True))
        selected={r['hash'].zfill(16):r for r in rows if r['hash'].zfill(16) in HOT}
        assert len(selected)==len(HOT)
        assert all(r['stage']==(4 if h in PIXEL_HOT else 0) for h,r in selected.items())
        assert set(selected)==set(HOT)
        target=ROOT/'out/native/ubo-vsps-containers';target.mkdir(exist_ok=True)
        for h,row in selected.items():shutil.copy2(row['path'],target/(h+'.bin'))
        assert {p.stem for p in target.glob('*.bin')}==set(HOT)
        receipt={h:{'hash':h,'stage':row['stage'],'path':Path(row['path']).relative_to(ROOT).as_posix(),
                    'sha256':hashlib.sha256(Path(row['path']).read_bytes()).hexdigest()} for h,row in selected.items()}
        (ROOT/'out/reports/native-ubo-inputs.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
        compiler=ROOT/'out/ubo-tools/xenos/XenosRecomp/XenosRecomp.exe'
        common=ROOT/'out/ubo-tools/eot-shader-ubo/shader_common.h'
        result=subprocess.run([str(compiler),str(target),str(ROOT/'out/native/ubo_hot_cache.cpp'),str(common)],capture_output=True,text=True)
        (ROOT/'out/reports/native-ubo-compiler.log').write_text(result.stdout+result.stderr,encoding='utf-8');result.check_returncode()
        if 'WARNING' in result.stdout+result.stderr:raise ValueError('Review shader variant warnings before merging')
    source=json.loads((ROOT/'out/reports/native-shader-hashes.json').read_text(encoding='utf-8'))
    manifest={int(k,16):int(v) for k,v in source.items()}
    receipt=merge([base,ROOT/'out/native/ubo_hot_cache.cpp'],ROOT/'out/native/shader_cache.cpp',
        Path('F:/msys2/mingw64/bin/zstd.exe'),ROOT/'out/native-tools/eot_shader_blob_check.exe',
        14398,manifest,{int(h,16) for h in HOT})
    receipt['baseline_cache_sha256']=old['cache_sha256']
    (ROOT/'out/reports/native-shader-merged.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(receipt['validation'],flush=True)
    from split_native_cache import main as split
    split()
if __name__=='__main__':main()
