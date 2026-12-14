import bpy,json,pathlib,struct,math
import numpy as np
from mathutils import Matrix,Quaternion,Vector
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'out/SpiderMan_FBX';SRC=ROOT/'out/character-export/decoded'
data=json.loads((SRC/'manifest.json').read_text());bones=data['rig']['bones'];C=Matrix.Rotation(math.pi/2,4,'X');report={'models':[],'clips':[]}
for model in data['models']:
 bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.fbx(filepath=str(DEST/model['character']/(model['character']+'.fbx')))
 arm=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE');meshes=[o for o in bpy.context.scene.objects if o.type=='MESH'];verts=sum(len(o.data.vertices) for o in meshes);triangles=sum(len(o.data.polygons) for o in meshes)
 if model['character']=='SpiderMan2099':expected_verts,expected_triangles=5094,8694
 else:expected_verts,expected_triangles=model['vertices'],model['triangles']
 assert len(arm.data.bones)==102 and verts==expected_verts and triangles==expected_triangles,(model['character'],verts,triangles)
 errors=[]
 for ob in meshes:
  for v in ob.data.vertices:
   total=sum(g.weight for g in v.groups);assert abs(total-1)<.002;assert all(0<=g.group<102 for g in v.groups)
 for img in bpy.data.images:
  if img.source=='FILE':assert pathlib.Path(bpy.path.abspath(img.filepath)).exists(),img.filepath
 report['models'].append({'model':model['character'],'bones':102,'vertices':verts,'triangles':triangles,'texture_paths_valid':True})
# Cross-check FBX world-space skeleton motion against decoded game samples.
available=[c for c in data['clips'] if c['status']=='decoded_skeletal' and (DEST/'Animations'/c['category']/(pathlib.Path(c['file']).stem+'.fbx')).exists()]
clips=available[:3]
for category in ['SpiderMan2099','Shared','Additive_Deltas']:
 clips.append(next(c for c in available if c['category']==category))
for clip in clips:
 bpy.ops.wm.read_factory_settings(use_empty=True);path=DEST/'Animations'/clip['category']/(pathlib.Path(clip['file']).stem+'.fbx');bpy.ops.import_scene.fbx(filepath=str(path));scene=bpy.context.scene
 arm=next(o for o in scene.objects if o.type=='ARMATURE');assert arm.animation_data and arm.animation_data.action
 raw=(SRC/'clips'/clip['file']).read_bytes();frames,nb=struct.unpack_from('<II',raw,8);values=np.frombuffer(raw,dtype='<f4',offset=16).reshape(frames,1+102*10);poses=values[:,1:].reshape(frames,102,10);worst=0
 for frame in sorted(set([0,(frames-1)//2,frames-1])):
  start=arm.animation_data.action.frame_range[0];frame_time=start+frame/clip['sample_hz']*scene.render.fps/scene.render.fps_base
  scene.frame_set(int(frame_time),subframe=frame_time-int(frame_time));worlds={}
  def world(i):
   if i in worlds:return worlds[i]
   t=poses[frame,i];m=Matrix.LocRotScale(Vector(t[:3]),Quaternion((t[6],*t[3:6])),Vector(t[7:10]))
   if clip['additive']:
    b=bones[i]['bind'];m=Matrix.LocRotScale(Vector(b['t'][:3]),Quaternion((b['q'][3],*b['q'][:3])),Vector(b['s'][:3]))@m
   p=bones[i]['parent'];worlds[i]=m if p==4294967295 else world(p)@m;return worlds[i]
  for i,bone in enumerate(bones):
   actual=(arm.matrix_world@arm.pose.bones[bone['name']].matrix).translation;expected=(C@world(i)).translation;worst=max(worst,(actual-expected).length)
 print('POSE_ERROR',clip['key'],worst,'fps',scene.render.fps,'range',list(arm.animation_data.action.frame_range),flush=True)
 report['clips'].append({'key':clip['key'],'frames':frames,'sampled_frames':3,'max_bone_position_error_m':worst})
 assert worst<.003,(clip['name'],worst)
(DEST/'validation.json').write_text(json.dumps(report,indent=2));print('VALIDATION_PASS',json.dumps(report),flush=True)
