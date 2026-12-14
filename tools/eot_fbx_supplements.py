"""Preserve the two matched auxiliary clips on their own actual rigs."""
import bpy,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1];SRC=ROOT/'out/character-export/decoded/extras';DEST=ROOT/'out/SpiderMan_FBX/Animations/Extras'
report=[]
for entry in json.loads((SRC/'manifest.json').read_text()):
 bpy.ops.wm.read_factory_settings(use_empty=True);bpy.context.scene.render.fps=30;bpy.ops.import_scene.gltf(filepath=str(SRC/(entry['file']+'.glb')))
 for ob in list(bpy.context.scene.objects):
  if ob.type=='MESH':bpy.data.objects.remove(ob,do_unlink=True)
 arm=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
 for track in list(arm.animation_data.nla_tracks):arm.animation_data.nla_tracks.remove(track)
 action=next(a for a in bpy.data.actions if a.fcurves);arm.animation_data.action=action
 scene=bpy.context.scene;scene.render.fps=30;scene.frame_start=round(action.frame_range[0]);scene.frame_end=round(action.frame_range[1])
 DEST.mkdir(parents=True,exist_ok=True);path=DEST/(entry['file']+'.fbx')
 bpy.ops.export_scene.fbx(filepath=str(path),object_types={'ARMATURE'},add_leaf_bones=False,bake_anim=True,bake_anim_use_all_actions=False,bake_anim_use_nla_strips=False,bake_anim_simplify_factor=0.,use_custom_props=True)
 report.append(dict(entry,fbx=str(path.relative_to(DEST.parent.parent)),frames=scene.frame_end-scene.frame_start+1))
 print('SUPPLEMENT_EXPORTED',entry['file'],flush=True)
(DEST/'manifest.json').write_text(json.dumps(report,indent=2))
