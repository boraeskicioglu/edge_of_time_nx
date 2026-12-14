"""Read every generated FBX binary; check hierarchy, animation and numeric arrays."""
import bpy,json,pathlib,hashlib,collections
import numpy as np
from io_scene_fbx import parse_fbx
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'out/SpiderMan_FBX';SRC=ROOT/'out/character-export/decoded'
manifest=json.loads((SRC/'manifest.json').read_text());rows=[];expected=[]
for clip in manifest['clips']:
 if clip['status']=='decoded_skeletal':expected.append((DEST/'Animations'/clip['category']/(pathlib.Path(clip['file']).stem+'.fbx'),102,True))
extra=json.loads((DEST/'Animations/Extras/manifest.json').read_text())
for entry in extra:expected.append((DEST/entry['fbx'],entry['bones'],True))
for character in ['SpiderMan','SpiderMan2099']:expected.append((DEST/character/(character+'.fbx'),102,False))
assert len(expected)==868
assert set(p for p,_,_ in expected)==set(DEST.rglob('*.fbx'))
def walk(node):
 yield node
 for child in node.elems:yield from walk(child)
for i,(path,bones,animated) in enumerate(expected):
 root,version=parse_fbx.parse(str(path));assert version==7400
 objects=next(c for c in root.elems if c.id==b'Objects')
 actual_bones=sum(c.id==b'Model' and c.props[-1]==b'LimbNode' for c in objects.elems)
 stacks=sum(c.id==b'AnimationStack' for c in objects.elems)
 assert actual_bones==bones,(path,actual_bones,bones)
 assert stacks==int(animated),(path,stacks)
 for n in walk(objects):
  if n.id==b'KeyValueFloat':assert np.all(np.isfinite(n.props[0])),path
  if n.id==b'KeyTime':assert np.all(np.diff(np.asarray(n.props[0],dtype=np.int64))>=0),path
 rows.append({'file':str(path.relative_to(DEST)),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bones':bones,'animation':animated})
 if i%100==0:print('AUDITED',i,flush=True)
report={'status':'PASS','model_fbx':2,'body_animation_fbx':864,'auxiliary_animation_fbx':2,'files':rows,'all_fbx_parsed':True,'all_hierarchies_checked':True,'animation_arrays_finite':True,'body_categories':dict(collections.Counter(c['category'] for c in manifest['clips'] if c['status']=='decoded_skeletal'))}
(DEST/'validation-full.json').write_text(json.dumps(report,indent=2));print('ALL_FBX_PASS',len(rows),flush=True)
