"""Headless Blender FBX export of locally decoded EOT hero assets."""
import bpy, json, math, pathlib, struct, sys, time
import numpy as np
from mathutils import Matrix,Quaternion,Vector
ROOT=pathlib.Path(__file__).resolve().parents[1]
SRC=ROOT/'out/character-export/decoded'; DEST=ROOT/'out/SpiderMan_FBX'
DATA=json.loads((SRC/'manifest.json').read_text())
LIMIT=int(sys.argv[sys.argv.index('--')+1]) if '--' in sys.argv else 0
ARGS=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
SHARD=int(ARGS[1]) if len(ARGS)>1 else 0
WORKERS=int(ARGS[2]) if len(ARGS)>2 else 1
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
scene=bpy.context.scene;scene.render.fps=30
names=[b['name'] or 'bone_'+str(i) for i,b in enumerate(DATA['rig']['bones'])]
assert len(set(names))==102
worlds=[];binds=[]
for b in DATA['rig']['bones']:
 t=b['bind'];binds.append(Matrix.LocRotScale(Vector(t['t'][:3]),Quaternion((t['q'][3],*t['q'][:3])),Vector(t['s'][:3])))
def world(i):
 p=DATA['rig']['bones'][i]['parent'];return binds[i] if p==4294967295 else world(p)@binds[i]
worlds=[world(i) for i in range(102)]
armdata=bpy.data.armatures.new('EOT_Shared_102_Bones');arm=bpy.data.objects.new('EOT_Hero_Rig',armdata);scene.collection.objects.link(arm)
arm.rotation_euler[0]=math.pi/2
bpy.context.view_layer.objects.active=arm;arm.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
for i,name in enumerate(names):
 b=armdata.edit_bones.new(name);b.length=.04;b.matrix=worlds[i]
for i,b in enumerate(DATA['rig']['bones']):
 if b['parent']!=4294967295:armdata.edit_bones[names[i]].parent=armdata.edit_bones[names[b['parent']]]
bpy.ops.object.mode_set(mode='OBJECT')
for b in arm.pose.bones:b.rotation_mode='QUATERNION'
arm.animation_data_create()
texture_manifest=json.loads((DEST/'Textures/manifest.json').read_text());tex={t['crc']:DEST/'Textures'/t['file'] for t in texture_manifest if t['status']=='exported'}
normal_tex={t['crc']:DEST/'Textures'/t['normal_file'] for t in texture_manifest if 'normal_file' in t}
images={}
def image(crc):
 if crc not in images:images[crc]=bpy.data.images.load(str(tex[crc]),check_existing=True)
 return images[crc]
def material(info):
 mat=bpy.data.materials.new(info['name']);mat.use_nodes=True
 bsdf=mat.node_tree.nodes.get('Principled BSDF');bsdf.inputs['Roughness'].default_value=.55
 if info['diffuse_crc'] in tex:
  node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.image=image(info['diffuse_crc']);mat.node_tree.links.new(node.outputs['Color'],bsdf.inputs['Base Color'])
 for sampler in info['samplers']:
  if '_n[' in sampler['path'].lower() and sampler['crc'] in tex:
   node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.image=bpy.data.images.load(str(normal_tex[sampler['crc']]),check_existing=True);node.image.colorspace_settings.name='Non-Color'
   normal=mat.node_tree.nodes.new('ShaderNodeNormalMap');mat.node_tree.links.new(node.outputs['Color'],normal.inputs['Color']);mat.node_tree.links.new(normal.outputs['Normal'],bsdf.inputs['Normal']);break
 return mat
def glb(path):
 b=path.read_bytes();n=struct.unpack_from('<I',b,12)[0];d=json.loads(b[20:20+n]);base=28+n
 def acc(i):
  a=d['accessors'][i];v=d['bufferViews'][a['bufferView']];count={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']];dtype={5126:'<f4',5125:'<u4',5123:'<u2'}[a['componentType']]
  return np.frombuffer(b,dtype=dtype,count=a['count']*count,offset=base+v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(a['count'],count)
 return d,acc
def export(path,objects,animated=False):
 path.parent.mkdir(parents=True,exist_ok=True)
 bpy.ops.object.select_all(action='DESELECT')
 for ob in objects:ob.select_set(True)
 bpy.context.view_layer.objects.active=arm
 bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,object_types={'ARMATURE','MESH'},add_leaf_bones=False,use_armature_deform_only=False,axis_forward='-Z',axis_up='Y',apply_unit_scale=True,bake_anim=animated,bake_anim_use_all_actions=False,bake_anim_use_nla_strips=False,bake_anim_use_all_bones=False,bake_anim_force_startend_keying=True,bake_anim_simplify_factor=0.0,path_mode='RELATIVE',use_custom_props=True)
for model in DATA['models']:
 d,acc=glb(SRC/(model['character']+'.glb'));materials=[material(m) for m in model['materials']];objects=[]
 ibm=acc(d['skins'][0]['inverseBindMatrices']).reshape(102,4,4)
 max_bind_error=max(max(abs((worlds[i]@Matrix(ibm[i].T.tolist()))[r][c]-(1 if r==c else 0)) for r in range(4) for c in range(4)) for i in range(102))
 print('BIND_CHECK',model['character'],max_bind_error,flush=True)
 assert max_bind_error<.002
 for i,p in enumerate(d['meshes'][0]['primitives']):
  attrs=p['attributes'];verts=acc(attrs['POSITION']);tri=acc(p['indices']).reshape(-1,3);mesh=bpy.data.meshes.new(model['character']+'_'+str(i));mesh.from_pydata(verts.tolist(),[],tri.tolist());mesh.update()
  ob=bpy.data.objects.new(mesh.name,mesh);scene.collection.objects.link(ob);ob.parent=arm;ob.matrix_parent_inverse=Matrix.Identity(4)
  ob['eot_auxiliary']=('Hidden' in model['materials'][p['material']]['name'] or model['materials'][p['material']]['name'].startswith('VFX_'))
  if ob['eot_auxiliary']:ob.hide_render=True;ob.hide_viewport=True
  mesh.materials.append(materials[p['material']]);groups=[ob.vertex_groups.new(name=n) for n in names]
  joints=acc(attrs['JOINTS_0']);weights=acc(attrs['WEIGHTS_0'])
  for v in range(len(verts)):
   for k in range(4):
    if weights[v,k]>0:groups[int(joints[v,k])].add([v],float(weights[v,k]),'REPLACE')
  modifier=ob.modifiers.new('EOT Skin','ARMATURE');modifier.object=arm
  if 'TEXCOORD_0' in attrs:
   uv=acc(attrs['TEXCOORD_0']);layer=mesh.uv_layers.new(name='UVMap')
   for loop in mesh.loops:layer.data[loop.index].uv=(uv[loop.vertex_index,0],1-uv[loop.vertex_index,1])
  if 'NORMAL' in attrs:mesh.use_auto_smooth=True;mesh.normals_split_custom_set_from_vertices(acc(attrs['NORMAL']).tolist())
  for poly in mesh.polygons:poly.use_smooth=True
  objects.append(ob)
 arm['source_game']='Spider-Man: Edge of Time (Xbox 360)';arm['shared_rig_crc']='2d225a8f'
 if SHARD==0:export(DEST/model['character']/(model['character']+'.fbx'),[arm]+objects)
 for ob in objects:ob.hide_render=True;ob.hide_set(True)
 if model['character']=='SpiderMan2099':spidey2099=objects
 else:spidey=objects
for ob in spidey:ob.hide_set(False);ob.hide_render=bool(ob['eot_auxiliary'])
if SHARD==0:bpy.ops.wm.save_as_mainfile(filepath=str(DEST/'SpiderMan_Models.blend'))
for ob in spidey+spidey2099:bpy.data.objects.remove(ob,do_unlink=True)
report=[];started=time.time()
for index,clip in enumerate(c for c in DATA['clips'] if c['status']=='decoded_skeletal'):
 if LIMIT and index>=LIMIT:break
 if index%WORKERS!=SHARD:continue
 dest=DEST/'Animations'/clip['category']/(pathlib.Path(clip['file']).stem+'.fbx')
 if dest.exists():report.append(dict(key=clip['key'],file=str(dest.relative_to(DEST)),status='existing'));continue
 raw=(SRC/'clips'/clip['file']).read_bytes();assert raw[:8]==b'EOTA0001'
 frames,bones=struct.unpack_from('<II',raw,8);assert bones==102
 values=np.frombuffer(raw,dtype='<f4',offset=16).reshape(frames,1+102*10);times=values[:,0];poses=values[:,1:].reshape(frames,102,10)
 assert np.all(np.isfinite(poses));assert len(times)==frames
 hz=clip['sample_hz'];scene.render.fps=round(hz);scene.render.fps_base=round(hz)/hz
 scene.frame_start=1;scene.frame_end=frames
 action=bpy.data.actions.new(clip['name']);arm.animation_data.action=action
 arm['clip_name']=clip['name'];arm['clip_crc']=clip['crc'];arm['additive_delta']=clip['additive'];arm['duration_seconds']=clip['duration'];arm['source_package']=clip['package'];arm['morph_track_count_unconverted']=clip['morphs']
 framecoords=np.arange(1,frames+1,dtype=np.float32)
 for bi in sorted(set(clip['tracks'])):
  b=DATA['rig']['bones'][bi]['bind'];t=poses[:,bi,:3];q=poses[:,bi,3:7];s=poses[:,bi,7:10]
  if not clip['additive']:
   inv=Quaternion((b['q'][3],*b['q'][:3])).conjugated();rot=np.array(inv.to_matrix(),dtype=np.float32)
   t=(t-np.array(b['t'][:3]))@rot.T
   x,y,z,w=q.T;ax,ay,az,aw=inv.x,inv.y,inv.z,inv.w
   q=np.stack((aw*x+ax*w+ay*z-az*y,aw*y-ax*z+ay*w+az*x,aw*z+ax*y-ay*x+az*w,aw*w-ax*x-ay*y-az*z),axis=1)
  q=q[:,[3,0,1,2]].copy()
  for frame in range(1,frames):
   if np.dot(q[frame-1],q[frame])<0:q[frame]*=-1
  prefix='pose.bones['+json.dumps(names[bi])+']'
  for prop,arr in [('location',t),('rotation_quaternion',q),('scale',s)]:
   for component in range(arr.shape[1]):
    curve=action.fcurves.new(prefix+'.'+prop,index=component,action_group=names[bi]);points=curve.keyframe_points;points.add(frames);coords=np.empty(frames*2,dtype=np.float32);coords[::2]=framecoords;coords[1::2]=arr[:,component];points.foreach_set('co',coords)
    for point in points:point.interpolation='LINEAR'
    curve.update()
 scene.frame_set(1)
 export(dest,[arm],True)
 report.append(dict(key=clip['key'],file=str(dest.relative_to(DEST)),frames=frames,status='exported',bytes=dest.stat().st_size))
 arm.animation_data.action=None;bpy.data.actions.remove(action)
 for b in arm.pose.bones:b.matrix_basis=Matrix.Identity(4)
 (DEST/('fbx-export-progress-'+str(SHARD)+'.json')).write_text(json.dumps(report,indent=2))
 print('CLIP_EXPORTED',index+1,clip['name'],'elapsed',round(time.time()-started,1),flush=True)
print('EXPORT_DONE',len(report),flush=True)
