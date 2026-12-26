import bpy, sys, math, os
a = sys.argv[sys.argv.index('--') + 1:]; BL, OUT = a[0], a[1]; W='/home/user/work'
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
if os.environ.get('BODYNPZ'):
    import numpy as np; _b = np.load(os.environ['BODYNPZ']); me = bpy.data.meshes.new('body'); me.from_pydata(_b['body'].tolist(), [], _b['bodyF'].tolist()); me.update()
    for p_ in me.polygons: p_.use_smooth = True
    ob_ = bpy.data.objects.new('body', me); sc.collection.objects.link(ob_)
    mt_ = bpy.data.materials.new('skin'); mt_.use_nodes = True; mt_.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.55, 0.33, 0.24, 1); me.materials.append(mt_)
else:
    bpy.ops.import_scene.gltf(filepath=f'{W}/body/manas_body_apose.glb')
for o in sc.objects:
    if o.type=='MESH' and o.name not in [x for x in bpy.data.objects.keys() if x.startswith('tee')]:
        pass
sc.render.engine='CYCLES'; sc.cycles.samples=int(os.environ.get('SAMPLES','48')); sc.cycles.device='CPU'
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(0.93,0.93,0.92,1); w.node_tree.nodes['Background'].inputs[1].default_value=0.9
for nm,loc,e in [('k',(1.5,-2.5,2.2),400),('f',(-2.2,-1.5,1.5),180),('r',(0,2.5,2.2),250)]:
    l=bpy.data.objects.new(nm,bpy.data.lights.new(nm,'AREA')); l.data.energy=e; l.data.size=2; l.location=loc; sc.collection.objects.link(l)
    c=l.constraints.new('TRACK_TO'); t=bpy.data.objects.new('t'+nm,None); t.location=(0,0,1.2); sc.collection.objects.link(t); c.target=t
sc.view_settings.view_transform='Standard'; sc.view_settings.exposure=float(os.environ.get('EXPO','-0.3'))
sc.render.resolution_x=520; sc.render.resolution_y=640
cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera=cam; cam.data.lens=85
for name,ang in [('f',0),('s',70),('b',180)]:
    r=math.radians(ang); cam.location=(3.0*math.sin(r),-3.0*math.cos(r),1.25); cam.rotation_euler=(math.radians(90),0,r)
    sc.render.filepath=f'{OUT}_{name}.png'; bpy.ops.render.render(write_still=True)
