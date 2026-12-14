"""Export only the two heroes' referenced textures using the existing PKZ reader."""
import concurrent.futures, hashlib, json, os, pathlib, re, subprocess
from PIL import Image
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[1]
decoded=ROOT/'out/character-export/decoded'
target=ROOT/'out/SpiderMan_FBX/Textures'
target.mkdir(parents=True,exist_ok=True)
manifest=json.loads((decoded/'manifest.json').read_text())
textures={t['crc']:t for t in manifest['textures']}
needed={s['crc'] for m in manifest['models'] for material in m['materials'] for s in material['samplers']}
env=os.environ.copy();env['PATH']='F:/msys2/mingw64/bin;'+env['PATH']
def export(crc):
    source=textures.get(crc)
    if not source:return {'crc':crc,'status':'not_found'}
    name=re.sub(r'[^A-Za-z0-9_.-]','_',source['name'])+'.png'
    path=target/name
    result=subprocess.run([str(ROOT/'out/native-tools/pkz/pkztool.exe'),'texture',str(ROOT/'assets/game_root/Data'/source['package']),source['name'],str(path)],capture_output=True,text=True,env=env)
    if result.returncode: return dict(source,status='error',error=result.stderr)
    return dict(source,status='exported',file=name,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(export,sorted(needed)))
for row in results:
    if row['status']=='exported' and '_N_' in row['file']:
        # Xbox DXT5nm stores X in alpha and Y in green; reconstruct tangent Z.
        im=np.asarray(Image.open(target/row['file']).convert('RGBA'),dtype=np.float32)/255
        x=im[:,:,3]*2-1;y=im[:,:,1]*2-1
        z=np.sqrt(np.maximum(0,1-x*x-y*y))
        rgb=np.stack((x*.5+.5,-y*.5+.5,z*.5+.5),axis=2)
        converted=row['file'][:-4]+'_OpenGL.png'
        Image.fromarray(np.clip(np.round(rgb*255),0,255).astype(np.uint8)).save(target/converted)
        row['normal_file']=converted
(target/'manifest.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print(json.dumps({'textures':len(results),'errors':[x for x in results if x['status']!='exported']}))
