import bpy,math,pathlib,json
from mathutils import Vector
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'out/SpiderMan_FBX'
bpy.ops.wm.open_mainfile(filepath=str(DEST/'SpiderMan_Models.blend'))
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=12;scene.render.resolution_x=600;scene.render.resolution_y=700;scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Studio');scene.world.use_nodes=True;scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.08,.08,.08,1)
scene.view_settings.view_transform='Standard';scene.view_settings.look='Medium High Contrast'
camera_data=bpy.data.cameras.new('Preview');camera=bpy.data.objects.new('Preview',camera_data);scene.collection.objects.link(camera);scene.camera=camera
for pos,power,size in [((3,-4,4),450,4),((-3,-2,3),300,3),((0,3,3),500,3)]:
 d=bpy.data.lights.new('Studio Light','AREA');d.energy=power;d.size=size;o=bpy.data.objects.new('Studio Light',d);scene.collection.objects.link(o);o.location=pos;o.rotation_euler=(Vector((0,0,.8))-o.location).to_track_quat('-Z','Y').to_euler()
for character in ['SpiderMan','SpiderMan2099']:
 meshes=[]
 for o in scene.objects:
  if o.type=='MESH':
   active=o.name.startswith(character+'_') and not o.get('eot_auxiliary',False);o.hide_render=not active;o.hide_set(not active)
   if active:meshes.append(o)
 points=[o.matrix_world@Vector(p) for o in meshes for p in o.bound_box];lo=Vector(tuple(min(p[i] for p in points) for i in range(3)));hi=Vector(tuple(max(p[i] for p in points) for i in range(3)));center=(lo+hi)/2
 print('BOUNDS',character,list(lo),list(hi),flush=True)
 camera.location=center+Vector((2.7,-4,1.3));camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler();camera_data.type='ORTHO';camera_data.ortho_scale=max(hi-lo)*1.3
 scene.render.filepath=str(DEST/(character+'_preview.png'));bpy.ops.render.render(write_still=True)
