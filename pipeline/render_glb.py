# usage: bpy python render_glb.py out.png file1.glb [file2.glb ...]
import bpy, sys, math, mathutils
args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
out=args[0]; files=args[1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
for f in files: bpy.ops.import_scene.gltf(filepath=f)
sc=bpy.context.scene
sc.render.engine='CYCLES'; sc.cycles.device='CPU'; sc.cycles.samples=24; sc.cycles.use_denoising=True
sc.render.resolution_x=1500; sc.render.resolution_y=1000
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(0.9,0.9,0.92,1); w.node_tree.nodes['Background'].inputs[1].default_value=0.6
objs=[o for o in sc.objects if o.type=='MESH']
# three copies side by side: front, side, back
grp=[]
import copy
for k,ang in enumerate([0,90,180]):
    for o in objs:
        c=o if k==0 else o.copy()
        if k: c.data=o.data; sc.collection.objects.link(c)
        c.rotation_mode='XYZ'; c.rotation_euler=(0,0,math.radians(ang))
        c.location=((k-1)*0.9,0,0)
# glTF import gives Y-up -> Z-up rotation already on objects; ensure: reset and apply ours
cam=bpy.data.objects.new('cam',bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=2.9
cam.location=(0,-6,0.88); cam.rotation_euler=(math.radians(90),0,0)
for loc,e in [((-3,-4,4),450),((4,-2,3),250),((0,5,3),250)]:
    l=bpy.data.objects.new('l',bpy.data.lights.new('l','AREA')); l.data.energy=e; l.data.size=3; l.location=loc
    sc.collection.objects.link(l); l.rotation_euler=(mathutils.Vector((0,0,0.9))-mathutils.Vector(loc)).to_track_quat('-Z','Y').to_euler()
sc.render.filepath=out; bpy.ops.render.render(write_still=True)
