import bpy, sys, os
a = sys.argv[sys.argv.index('--') + 1:]; BL, OUT = a[0], a[1]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
for o in sc.objects:
    o.select_set(o.type == 'MESH')
    for m in list(getattr(o, 'modifiers', [])):
        if m.type == 'SUBSURF': o.modifiers.remove(m)   # the web viewer smooths shading itself; keeps the file small
for mt in bpy.data.materials:   # glTF can't carry Blender's procedural wood or the sheen we use for renders
    if not mt.use_nodes: continue
    b = mt.node_tree.nodes.get('Principled BSDF')
    if not b: continue
    if mt.name == 'wood':
        for l in list(b.inputs['Base Color'].links): mt.node_tree.links.remove(l)
        b.inputs['Base Color'].default_value = (0.40, 0.24, 0.11, 1)
    try: b.inputs['Sheen Weight'].default_value = 0.0
    except Exception: pass
for im in bpy.data.images:
    if im.size[0] > 2048: im.scale(2048, im.size[1] * 2048 // im.size[0])
bpy.context.view_layer.objects.active = [o for o in sc.objects if o.type == 'MESH'][0]
bpy.ops.export_scene.gltf(filepath=OUT, use_selection=True, export_apply=True, export_image_format='JPEG', export_jpeg_quality=85, export_yup=True)
print('exported', os.path.getsize(OUT))
