"""Build a Blender scene: the hanger plus a simulated garment from an .npz (V, F, per-corner UV); save .blend and a .glb."""
import bpy, sys, numpy as np, math, os
a = sys.argv[sys.argv.index('--') + 1:]; GID, NPZ, TAG = a[0], a[1], a[2]
W = '/home/user/work'
bpy.ops.wm.open_mainfile(filepath=f'{W}/hang/{GID}_hung.blend')  # has the hanger (bar_m, hook_m) and materials
sc = bpy.context.scene
for o in list(sc.objects):
    if o.type == 'MESH' and o.name not in ('bar_m', 'hook_m'): bpy.data.objects.remove(o)
bar = bpy.data.objects.get('bar_m')
if bar: bar.scale[0] = float(os.environ.get('BARX', '0.94'))
D = np.load(NPZ); V, F, UV = D['V'], D['F'], D['UV']
me = bpy.data.meshes.new(GID); me.from_pydata(V.tolist(), [], F.tolist()); me.update()
uv = me.uv_layers.new(name='UVMap'); uvd = UV.reshape(-1, 2)
for poly in me.polygons:
    for k, li in enumerate(poly.loop_indices): uv.data[li].uv = uvd[poly.index * 3 + k]
for p in me.polygons: p.use_smooth = True
ob = bpy.data.objects.new(GID, me); sc.collection.objects.link(ob)
mat = bpy.data.materials.get(GID) or bpy.data.materials.new(GID)
mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial'); bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(bsdf.outputs[0], out.inputs[0])
tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(f'{W}/garments/{GID}_albedo.jpg'); nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
ntex = nt.nodes.new('ShaderNodeTexImage'); ntex.image = bpy.data.images.load(f'{W}/garments/{GID}_normal.jpg'); ntex.image.colorspace_settings.name = 'Non-Color'
nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.5
nt.links.new(ntex.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
bsdf.inputs['Roughness'].default_value = 0.92
try: bsdf.inputs['Sheen Weight'].default_value = 0.4; bsdf.inputs['Sheen Roughness'].default_value = 0.5
except Exception: pass
me.materials.append(mat)
sm = ob.modifiers.new('smooth', 'CORRECTIVE_SMOOTH') if False else ob.modifiers.new('smooth', 'SMOOTH'); sm.factor = 0.4; sm.iterations = int(os.environ.get('SMOOTH', '2'))
so = ob.modifiers.new('thick', 'SOLIDIFY'); so.thickness = 0.0015; so.offset = 1.0
sub = ob.modifiers.new('sub', 'SUBSURF'); sub.levels = 1; sub.render_levels = 1
bpy.ops.wm.save_as_mainfile(filepath=f'{W}/hang/{GID}_{TAG}.blend')
print('saved scene', len(V), 'verts')
