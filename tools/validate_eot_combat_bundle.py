"""Audit every take and embedded image, then import and compare representative poses."""
import bpy,collections,hashlib,json,math,pathlib,struct,sys,time
import numpy as np
from mathutils import Matrix,Quaternion,Vector
from io_scene_fbx import parse_fbx
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'out/SpiderMan_Combat_FBX';SOURCE=ROOT/'out/character-export/decoded'
CHAR=sys.argv[sys.argv.index('--')+1]
selection=json.loads((DEST/'selection.json').read_text());source=json.loads((SOURCE/'manifest.json').read_text())
clips=[c for c in selection['selected'] if CHAR in c['characters']]
receipt=json.loads((DEST/(CHAR+'_takes.json')).read_text());path=DEST/(CHAR+'_Combat.fbx')
def audit_binary():
 root,version=parse_fbx.parse(str(path));assert version==7400
 objects=next(c for c in root.elems if c.id==b'Objects');connections=next(c for c in root.elems if c.id==b'Connections')
 by_id={c.props[0]:c for c in objects.elems}
 def children(n,ident):return [x for x in n.elems if x.id==ident]
 def label(n):return n.props[1].split(b'\x00\x01')[0].decode('utf-8')
 stacks={label(n):n for n in objects.elems if n.id==b'AnimationStack'}
 assert set(stacks)=={c['take'] for c in clips},(len(stacks),len(clips))
 bone_ids={n.props[0] for n in objects.elems if n.id==b'Model' and n.props[-1]==b'LimbNode'}
 mesh_nodes=[n for n in objects.elems if n.id==b'Model' and n.props[-1]==b'Mesh']
 assert len(bone_ids)==102 and len(mesh_nodes)==(3 if CHAR=='SpiderMan' else 2)
 incoming=collections.defaultdict(list);outgoing=collections.defaultdict(list)
 for c in connections.elems:
  if c.id==b'C' and len(c.props)>=3:
   incoming[c.props[2]].append(c.props[1]);outgoing[c.props[1]].append(c.props[2])
 durations={c['take']:c['fbx_duration'] for c in receipt['takes']}
 rates={};curves=0;duration_error=0;sample_time_error=0
 for clip in clips:
  stack=stacks[clip['take']];p=next(n for n in stack.elems if n.id==b'Properties70');props={n.props[0]:n.props[-1] for n in p.elems}
  duration=(props.get(b'LocalStop',0)-props.get(b'LocalStart',0))/46186158000
  duration_error=max(duration_error,abs(duration-durations[clip['take']]))
  layers=[by_id[i] for i in incoming[stack.props[0]] if i in by_id and by_id[i].id==b'AnimationLayer'];assert len(layers)==1
  cnodes=[by_id[i] for i in incoming[layers[0].props[0]] if i in by_id and by_id[i].id==b'AnimationCurveNode']
  targets={i for n in cnodes for i in outgoing[n.props[0]] if i in bone_ids};assert targets==bone_ids
  raw=(SOURCE/'clips'/clip['file']).read_bytes();frames,nb=struct.unpack_from('<II',raw,8);v=np.frombuffer(raw,dtype='<f4',offset=16).reshape(frames,1021);times=v[:,0].astype(np.float64)
  if times[-1]==times[0]:times=np.arange(frames)/clip['sample_hz']
  else:times=np.unique(times)
  expected_times=((1+30*times).astype(np.float32).astype(np.float64)-1)/30
  for n in cnodes:
   for cid in incoming[n.props[0]]:
    curve=by_id.get(cid)
    if curve is None or curve.id!=b'AnimationCurve':continue
    kt=next(c for c in curve.elems if c.id==b'KeyTime').props[0];kv=next(c for c in curve.elems if c.id==b'KeyValueFloat').props[0]
    assert len(kt)==len(kv)==len(expected_times),(clip['take'],len(kt),len(expected_times))
    assert np.all(np.isfinite(kv)) and np.all(np.diff(np.asarray(kt,dtype=np.int64))>=0)
    error=np.max(np.abs(np.asarray(kt,dtype=np.float64)/46186158000-expected_times));sample_time_error=max(sample_time_error,float(error));curves+=1
  rates[clip['take']]=clip['sample_hz']
 assert duration_error<1e-6 and sample_time_error<1e-7,(duration_error,sample_time_error)
 source_images={hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'out/SpiderMan_FBX/Textures').glob('*.png')}
 videos=[n for n in objects.elems if n.id==b'Video'];embedded=[]
 for video in videos:
  content=next(c for c in video.elems if c.id==b'Content').props[0]
  assert content.startswith(b'\x89PNG\r\n\x1a\n') and hashlib.sha256(content).hexdigest() in source_images
  embedded.append({'name':label(video),'bytes':len(content),'sha256':hashlib.sha256(content).hexdigest()})
 assert len(embedded)==2
 print('BINARY_PASS',CHAR,len(stacks),'curves',curves,'time_error',sample_time_error,flush=True)
 return {'status':'PASS','bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'curves':curves,'embedded':embedded,'sample_time_error':sample_time_error,'duration_error':duration_error}
cache=DEST/(CHAR+'_binary_validation.json')
if '--import-only' in sys.argv:
 binary=json.loads(cache.read_text());assert binary['status']=='PASS' and binary['sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
else:
 binary=audit_binary();cache.write_text(json.dumps(binary,indent=2),encoding='utf-8')
embedded=binary['embedded'];sample_time_error=binary['sample_time_error'];duration_error=binary['duration_error']

# Import a link in the QA folder, so extracted FBX textures do not clutter delivery.
qa=ROOT/'out/character-export/combat-qa'/CHAR;qa.mkdir(parents=True,exist_ok=True);portable=qa/path.name
if portable.exists():portable.unlink()
portable.hardlink_to(path)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(portable),use_image_search=False)
scene=bpy.context.scene;arm=next(o for o in scene.objects if o.type=='ARMATURE')
meshes=[o for o in scene.objects if o.type=='MESH']
expected=(4907,8244) if CHAR=='SpiderMan' else (5094,8694)
assert (sum(len(o.data.vertices) for o in meshes),sum(len(o.data.polygons) for o in meshes))==expected
assert len(arm.data.bones)==102
for ob in meshes:
 assert any(m.type=='ARMATURE' and m.object==arm for m in ob.modifiers)
 for v in ob.data.vertices:assert abs(sum(g.weight for g in v.groups)-1)<.002
for image in bpy.data.images:
 if image.source=='FILE':
  # Blender loads packed images lazily; requesting dimensions loads their pixels.
  dimensions=list(image.size)
  assert dimensions[0]>0 and dimensions[1]>0 and image.has_data,image.name
  assert image.packed_file is not None or pathlib.Path(bpy.path.abspath(image.filepath)).exists(),image.filepath
actions={}
import_names=[(arm.name+'|'+c['take'])[:63] for c in clips]
assert len(set(import_names))==len(clips)
for c in clips:
 # FBX labels keep the full take name; Blender limits imported ID names to 63 bytes.
 name=(arm.name+'|'+c['take'])[:63]
 action=bpy.data.actions.get(name);assert action is not None,name;actions[c['key']]=action
assert len(bpy.data.actions)==len(clips),(len(bpy.data.actions),len(clips))
print('IMPORT_PASS',CHAR,len(actions),flush=True)
samples=[]
for predicate in [lambda c:'Combat_Aerial' in c['name'],lambda c:c['combat_group']=='Damage_Stun_Death' and not c['additive'],lambda c:'GrabObjAttackThrow' in c['name'],lambda c:c['combat_group']=='Web_Attack',lambda c:c['sample_hz']>79,lambda c:c['additive'] and 'Hurt' in c['name'],lambda c:c['package'].startswith('Boss')]:
 c=next(c for c in clips if predicate(c))
 if c not in samples:samples.append(c)
C=Matrix.Rotation(math.pi/2,4,'X');bones=source['rig']['bones'];results=[]
for clip in samples:
 action=actions[clip['key']];arm.animation_data.action=action
 raw=(SOURCE/'clips'/clip['file']).read_bytes();frames,nb=struct.unpack_from('<II',raw,8);values=np.frombuffer(raw,dtype='<f4',offset=16).reshape(frames,1021);poses=values[:,1:].reshape(frames,102,10)
 worst=0;rotation_error=0
 for frame in sorted(set([0,(frames-1)//2,frames-1])):
  t=float(values[frame,0]);f=float(action.frame_range[0])+t*scene.render.fps/scene.render.fps_base
  scene.frame_set(int(f),subframe=f-int(f));worlds={}
  def world(i):
   if i in worlds:return worlds[i]
   tr=poses[frame,i];local=Matrix.LocRotScale(Vector(tr[:3]),Quaternion((tr[6],*tr[3:6])),Vector(tr[7:10]))
   if clip['additive']:
    b=bones[i]['bind'];local=Matrix.LocRotScale(Vector(b['t'][:3]),Quaternion((b['q'][3],*b['q'][:3])),Vector(b['s'][:3]))@local
   parent=bones[i]['parent'];worlds[i]=local if parent==4294967295 else world(parent)@local;return worlds[i]
  for i,b in enumerate(bones):
   actual=arm.matrix_world@arm.pose.bones[b['name']].matrix;expected_world=C@world(i)
   worst=max(worst,(actual.translation-expected_world.translation).length)
   dot=min(1.,abs(actual.to_quaternion().normalized().dot(expected_world.to_quaternion().normalized())))
   rotation_error=max(rotation_error,2*math.acos(dot))
 assert worst<.003 and rotation_error<.01,(clip['take'],worst,rotation_error)
 results.append({'take':clip['take'],'source_hz':clip['sample_hz'],'additive':clip['additive'],'max_bone_position_error_metres':worst,'max_bone_rotation_error_degrees':math.degrees(rotation_error)})
 print('POSE_PASS',CHAR,clip['take'],worst,math.degrees(rotation_error),flush=True)
report={'status':'PASS','character':CHAR,'file':path.name,'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'takes':len(clips),'bones':102,'vertices':expected[0],'triangles':expected[1],'all_takes_attached_to_model':True,'all_key_times_match_sources':True,'max_timestamp_error_seconds':sample_time_error,'max_duration_error_seconds':duration_error,'embedded_pngs':embedded,'imported_action_count':len(actions),'pose_checks':results}
(DEST/(CHAR+'_validation.json')).write_text(json.dumps(report,indent=2),encoding='utf-8')
print('COMBAT_BUNDLE_VALIDATED',CHAR,flush=True)
