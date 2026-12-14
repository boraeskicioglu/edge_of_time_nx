"""Embed each hero's combat takes and textures in one FBX, preserving sample times."""
import bpy, inspect, json, pathlib, struct, sys, time
import numpy as np
from mathutils import Matrix, Quaternion
from io_scene_fbx import export_fbx_bin

ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=ROOT/'out/character-export/decoded'
DEST=ROOT/'out/SpiderMan_Combat_FBX'
CHARACTER=sys.argv[sys.argv.index('--')+1]
assert CHARACTER in ('SpiderMan','SpiderMan2099')
selection=json.loads((DEST/'selection.json').read_text())
source=json.loads((SOURCE/'manifest.json').read_text())
clips=[c for c in selection['selected'] if CHARACTER in c['characters']]
bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/SpiderMan_FBX/SpiderMan_Models.blend'))
bpy.context.preferences.filepaths.save_version=0
scene=bpy.context.scene;scene.render.fps=30;scene.render.fps_base=1
arm=next(o for o in scene.objects if o.type=='ARMATURE')
for ob in list(scene.objects):
    if ob.type=='MESH':
        keep=ob.name.startswith(CHARACTER+'_') and not ob.get('eot_auxiliary',False)
        if not keep:bpy.data.objects.remove(ob,do_unlink=True)
        else:ob.hide_render=False;ob.hide_viewport=False;ob.hide_set(False)
arm.name=CHARACTER+'_Rig';arm.data.name=CHARACTER+'_Skeleton'
arm.hide_viewport=False;arm.hide_set(False)
arm.animation_data_create()
for track in list(arm.animation_data.nla_tracks):arm.animation_data.nla_tracks.remove(track)
arm.animation_data.action=None
for action in list(bpy.data.actions):bpy.data.actions.remove(action)
names=[b['name'] for b in source['rig']['bones']]
assert len(arm.data.bones)==102 and all(n in arm.data.bones for n in names)
for bone in arm.pose.bones:bone.rotation_mode='QUATERNION';bone.matrix_basis=Matrix.Identity(4)
sample_frames={};reports=[];started=time.monotonic()

for number,clip in enumerate(clips,1):
    raw=(SOURCE/'clips'/clip['file']).read_bytes();assert raw[:8]==b'EOTA0001'
    frames,bones=struct.unpack_from('<II',raw,8);assert bones==102
    values=np.frombuffer(raw,dtype='<f4',offset=16).reshape(frames,1+102*10)
    times=values[:,0].astype(np.float64);poses=values[:,1:].reshape(frames,102,10)
    assert np.all(np.isfinite(values)) and np.all(np.diff(times)>=0)
    zero_duration=bool(times[-1]==times[0])
    if zero_duration:times=np.arange(frames,dtype=np.float64)/clip['sample_hz']
    else:
        times,indices=np.unique(times,return_index=True);poses=poses[indices];frames=len(times)
    coords=(1+30*times).astype(np.float32)
    assert np.all(np.diff(coords)>0)
    action=bpy.data.actions.new(clip['take']);assert action.name==clip['take']
    action.use_fake_user=True
    action['eot_source_clip']=clip['name'];action['eot_additive']=clip['additive']
    action['eot_sample_rate']=clip['sample_hz'];action['eot_source_duration']=clip['duration']
    for bi in range(102):
        bind=source['rig']['bones'][bi]['bind'];t=poses[:,bi,:3];q=poses[:,bi,3:7];s=poses[:,bi,7:10]
        if not clip['additive']:
            inv=Quaternion((bind['q'][3],*bind['q'][:3])).conjugated();rot=np.array(inv.to_matrix(),dtype=np.float32)
            t=(t-np.array(bind['t'][:3]))@rot.T
            x,y,z,w=q.T;ax,ay,az,aw=inv.x,inv.y,inv.z,inv.w
            q=np.stack((aw*x+ax*w+ay*z-az*y,aw*y-ax*z+ay*w+az*x,aw*z+ax*y-ay*x+az*w,aw*w-ax*x-ay*y-az*z),axis=1)
        q=q[:,[3,0,1,2]].copy()
        for frame in range(1,frames):
            if np.dot(q[frame-1],q[frame])<0:q[frame]*=-1
        prefix='pose.bones['+json.dumps(names[bi])+']'
        # Every take defines all bones, so unanimated bones cannot inherit another take's pose.
        for prop,array in [('location',t),('rotation_quaternion',q),('scale',s)]:
            for component in range(array.shape[1]):
                vals=array[:,component]
                constant=bool(np.all(vals==vals[0]))
                indices=[0,frames-1] if constant else np.arange(frames)
                curve=action.fcurves.new(prefix+'.'+prop,index=component,action_group=names[bi])
                points=curve.keyframe_points;points.add(len(indices));pairs=np.empty(len(indices)*2,dtype=np.float32)
                pairs[::2]=coords[indices];pairs[1::2]=vals[indices];points.foreach_set('co',pairs)
                for point in points:point.interpolation='LINEAR'
                curve.update()
    sample_frames[action.name]=[float(x) for x in coords]
    reports.append({'key':clip['key'],'take':action.name,'group':clip['combat_group'],'original_name':clip['name'],'duration':clip['duration'],'fbx_duration':float(times[-1]-times[0]),'samples':frames,'source_hz':clip['sample_hz'],'additive':clip['additive'],'static_pose':zero_duration})
    if number%25==0:print('ACTIONS_READY',CHARACTER,number,len(clips),'elapsed',round(time.monotonic()-started,1),flush=True)

# Blender 3.4's normal bake uses one constant step for every take. EOT clips have
# several sample rates (30..80 Hz). Only substitute the sampling loop with each
# take's original timestamps; retain Blender's FBX hierarchy, skin and media writer.
original_bake=export_fbx_bin.fbx_animations_do
bake_source=inspect.getsource(original_bake)
old_loop='    currframe = f_start\n    while currframe <= f_end:'
assert bake_source.count(old_loop)==1 and bake_source.count('        currframe += bake_step')==1
bake_source=bake_source.replace('def fbx_animations_do(', 'def _eot_sampled_bake(',1)
bake_source=bake_source.replace(old_loop,'    for currframe in _eot_sample_frames[ref_id[1].name]:')
bake_source=bake_source.replace('        currframe += bake_step','')
export_fbx_bin.__dict__['_eot_sample_frames']=sample_frames
exec(compile(bake_source,'eot_timestamped_fbx_bake','exec'),export_fbx_bin.__dict__)
done=0
def sampled_bake(scene_data,ref_id,f_start,f_end,start_zero,objects=None,force_keep=False):
    global done
    if ref_id and ref_id[1].name in sample_frames:
        result=export_fbx_bin._eot_sampled_bake(scene_data,ref_id,f_start,f_end,start_zero,objects,force_keep)
        if result:result=(*result[:3],ref_id[1].name.encode('utf-8'),*result[4:])
        done+=1
        if done%25==0:print('TAKES_BAKED',CHARACTER,done,len(clips),'elapsed',round(time.monotonic()-started,1),flush=True)
        return result
    return original_bake(scene_data,ref_id,f_start,f_end,start_zero,objects,force_keep)
export_fbx_bin.fbx_animations_do=sampled_bake

arm['eot_character']=CHARACTER;arm['eot_combat_takes']=len(clips)
arm['eot_additive_takes']='ADD_ prefix: additive pose layers relative to bind pose'
arm.animation_data.action=None
scene.frame_start=1;scene.frame_end=max(round(c['frames']) for c in clips)
for bone in arm.pose.bones:bone.matrix_basis=Matrix.Identity(4)
scene.frame_set(1)
bpy.ops.object.select_all(action='DESELECT')
for ob in scene.objects:
    if ob.type in ('ARMATURE','MESH'):ob.select_set(True)
bpy.context.view_layer.objects.active=arm
file=DEST/(CHARACTER+'_Combat.fbx')
try:
    bpy.ops.export_scene.fbx(filepath=str(file),use_selection=True,object_types={'ARMATURE','MESH'},add_leaf_bones=False,use_armature_deform_only=False,axis_forward='-Z',axis_up='Y',apply_unit_scale=True,bake_anim=True,bake_anim_use_all_actions=True,bake_anim_use_nla_strips=False,bake_anim_use_all_bones=True,bake_anim_force_startend_keying=True,bake_anim_simplify_factor=0.,path_mode='COPY',embed_textures=True,use_custom_props=True)
finally:export_fbx_bin.fbx_animations_do=original_bake
assert done==len(clips),(done,len(clips))
(DEST/(CHARACTER+'_takes.json')).write_text(json.dumps({'character':CHARACTER,'file':file.name,'takes':reports,'embedded_textures':True,'source_timestamps_preserved':True,'bytes':file.stat().st_size},indent=2),encoding='utf-8')
print('BUNDLE_DONE',CHARACTER,len(clips),file.stat().st_size,'seconds',round(time.monotonic()-started,1),flush=True)
