"""Sew a garment pattern around a wooden hanger, let it hang under gravity with Blender cloth, render a catalog shot.
usage: python hang_drape.py <gid> <side front|back>"""
import bpy, bmesh, json, math, sys, os, numpy as np, time
GID = sys.argv[1]; W = '/home/user/work'; OUT = f'{W}/hang'
P = json.load(open(f'{W}/garments/{GID}_pattern.json')); cfg = P['cfg']
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
ZB = 1.50  # hanger bar centre height
# ---------- hanger: curved wooden bar + chrome hook
def tube(name, pts, r, mat):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 6; cu.use_fill_caps = True
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts): p.co = (*q, 1)
    ob = bpy.data.objects.new(name, cu); sc.collection.objects.link(ob); ob.data.materials.append(mat); return ob
wood = bpy.data.materials.new('wood'); wood.use_nodes = True; b = wood.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.42, 0.25, 0.12, 1); b.inputs['Roughness'].default_value = 0.45
nz = wood.node_tree.nodes.new('ShaderNodeTexWave'); nz.inputs['Scale'].default_value = 3; nz.inputs['Distortion'].default_value = 6
ramp = wood.node_tree.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color = (0.30, 0.17, 0.08, 1); ramp.color_ramp.elements[1].color = (0.50, 0.31, 0.15, 1)
wood.node_tree.links.new(nz.outputs['Fac'], ramp.inputs['Fac']); wood.node_tree.links.new(ramp.outputs['Color'], b.inputs['Base Color'])
metal = bpy.data.materials.new('metal'); metal.use_nodes = True; b = metal.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.8, 0.8, 0.82, 1); b.inputs['Metallic'].default_value = 1.0; b.inputs['Roughness'].default_value = 0.22
HW = float(os.environ.get('HW', '0.215'))
xs = np.linspace(-HW, HW, 41)
bar = [(x, 0, ZB - float(os.environ.get('DROP', '0.085')) * (abs(x) / HW) ** float(os.environ.get('POW', '1.6'))) for x in xs]
hanger = tube('bar', bar, 0.011, wood)
hook = [(0, 0, ZB + 0.008), (0, 0, ZB + 0.06)] + [(0.035 * math.sin(t), 0, ZB + 0.095 + 0.035 * math.cos(t)) for t in np.linspace(math.pi, -math.pi * 0.55, 30)]
hk = tube('hook', hook, 0.0028, metal)
def to_mesh(o):
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    m = bpy.data.objects.new(o.name + '_m', me); sc.collection.objects.link(m)
    for mt in o.data.materials: me.materials.append(mt)
    bpy.data.objects.remove(o); return m
hanger = to_mesh(hanger); hk = to_mesh(hk)
for o in (hanger, hk):
    for p in o.data.polygons: p.use_smooth = True
c = hanger.modifiers.new('col', 'COLLISION'); hanger.collision.thickness_outer = 0.004; hanger.collision.cloth_friction = 40; hanger.collision.damping = 0.8
c = hk.modifiers.new('col', 'COLLISION'); hk.collision.thickness_outer = 0.003; hk.collision.cloth_friction = 20
# ---------- pattern -> two flat panels either side of the bar
V2 = np.array(P['v2']); T = np.array(P['tris']); nb = P['nb']; tags = P['tags']; n = len(V2)
X = V2[:, 0] / 100; Z = ZB + 0.035 - V2[:, 1] / 100
GAP = float(os.environ.get('GAP', '0.024'))
front = np.stack([X, np.full(n, -GAP), Z], 1); back = np.stack([X, np.full(n, GAP), Z], 1)
verts = np.concatenate([front, back]).tolist()
faces = [list(t) for t in T] + [list(t[::-1] + n) for t in T]
sew = [(i, i + n) for i in range(nb) if tags[i] == '']
me = bpy.data.meshes.new(GID); me.from_pydata(verts, sew, faces); me.update()
ob = bpy.data.objects.new(GID, me); sc.collection.objects.link(ob)
uv = me.uv_layers.new(name='UVMap'); UV = np.concatenate([np.array(P['uvF']), np.array(P['uvB'])])
for poly in me.polygons:
    for li in poly.loop_indices: uv.data[li].uv = UV[me.loops[li].vertex_index]
for p in me.polygons: p.use_smooth = True
from scipy.spatial import cKDTree
openv = np.array([V2[i] for i in range(nb) if tags[i] != '']); dd, _ = cKDTree(openv).query(V2); wr = np.clip(1 - dd / 3.0, 0, 1)
rib = ob.vertex_groups.new(name='rib')
for i, w in enumerate(wr):
    if w > 0: rib.add([i, i + n], float(w), 'REPLACE')
MAT = dict(cotton_jersey=dict(mass=0.15, tension=20, compression=20, shear=8, bending=float(os.environ.get('BEND', '1.5')), thick=0.0015),
           fleece=dict(mass=0.30, tension=30, compression=30, shear=15, bending=1.2, thick=0.004),
           twill=dict(mass=0.30, tension=50, compression=50, shear=25, bending=2.5, thick=0.0025))[cfg['material']]
def cloth(o, sewing):
    cl = o.modifiers.new('cloth', 'CLOTH'); s = cl.settings
    s.quality = 12; s.mass = MAT['mass']; s.air_damping = 3.0
    s.tension_stiffness = MAT['tension']; s.compression_stiffness = MAT['compression']; s.shear_stiffness = MAT['shear']; s.bending_stiffness = MAT['bending']
    s.tension_damping = 10; s.compression_damping = 10; s.shear_damping = 10
    s.vertex_group_bending = 'rib'; s.bending_stiffness_max = MAT['bending'] * 12
    if sewing: s.use_sewing_springs = True; s.sewing_force_max = 6.0
    cs = cl.collision_settings; cs.collision_quality = 5; cs.distance_min = 0.003; cs.friction = float(os.environ.get('FRIC', '80'))
    cs.use_self_collision = not sewing; cs.self_distance_min = 0.002
    return cl
cl = cloth(ob, True); NF = int(os.environ.get('NF', '50')); cl.point_cache.frame_end = NF
ew = cl.settings.effector_weights; ew.gravity = 0.0
sc.frame_start = 1; sc.frame_end = 400; t0 = time.time()
for f in range(1, NF + 1): sc.frame_set(f)
def bake(o, name):
    dg = bpy.context.evaluated_depsgraph_get(); mm = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    r = bpy.data.objects.new(name, mm); sc.collection.objects.link(r); return r
res = bake(ob, GID + '_sewn'); m2 = res.data
bm = bmesh.new(); bm.from_mesh(m2); bm.verts.ensure_lookup_table(); tm = {}
for a_, b_ in sew:
    va, vb = bm.verts[a_], bm.verts[b_]
    if (va.co - vb.co).length < 0.03: mid = (va.co + vb.co) / 2; va.co = mid; vb.co = mid; tm[vb] = va
for e in [e for e in bm.edges if not e.link_faces]: bm.edges.remove(e)
bmesh.ops.weld_verts(bm, targetmap=tm); bm.to_mesh(m2); bm.free()
print('sewn, open seams', len(sew) - len(tm), round(time.time() - t0), 's', flush=True)
bpy.data.objects.remove(ob)
rv = res.vertex_groups.new(name='rib')
# rebuild rib weights by nearest original vertex
co = np.array([v.co[:] for v in m2.vertices]); orig = np.concatenate([front, back])
_, nn = cKDTree(orig).query(co)
for i, j in enumerate(nn):
    w = wr[j % n]
    if w > 0: rv.add([i], float(w), 'REPLACE')
# ---------- hang under gravity
cl2 = cloth(res, False); NG = int(os.environ.get('NG', '140')); cl2.point_cache.frame_end = NG
ew2 = cl2.settings.effector_weights; ew2.gravity = 0.05; ew2.keyframe_insert('gravity', frame=1); ew2.gravity = 1.0; ew2.keyframe_insert('gravity', frame=45)
sc.frame_set(1)
for f in range(1, NG + 1):
    sc.frame_set(f)
    if f % 20 == 0: print('hang frame', f, round(time.time() - t0), 's', flush=True)
fin = bake(res, GID + '_hung'); bpy.data.objects.remove(res); m2 = fin.data
MIR = os.environ.get('MIRROR', '')  # copy the drape of one side onto the other: 'left' keeps the -x side
if MIR:
    F = np.array([v.co[:] for v in m2.vertices]); oc = orig[nn]  # flat (pre-sew) position of each vertex
    side = -1 if MIR == 'left' else 1
    mo = oc.copy(); mo[:, 0] *= -1
    _, partner = cKDTree(oc).query(mo)
    Pm = F[partner].copy(); Pm[:, 0] *= -1
    w = np.clip((-side * oc[:, 0]) / 0.04, 0, 1)[:, None]
    F2 = (1 - w) * F + w * Pm
    for v, c_ in zip(m2.vertices, F2): v.co = c_
    print('mirrored', MIR, flush=True)
for p in m2.polygons: p.use_smooth = True
mat = bpy.data.materials.new(GID); mat.use_nodes = True; nt = mat.node_tree; bsdf = nt.nodes['Principled BSDF']
tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(f'{W}/garments/{GID}_albedo.jpg')
nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
ntex = nt.nodes.new('ShaderNodeTexImage'); ntex.image = bpy.data.images.load(f'{W}/garments/{GID}_normal.jpg'); ntex.image.colorspace_settings.name = 'Non-Color'
nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.5
nt.links.new(ntex.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
bsdf.inputs['Roughness'].default_value = 0.92
try: bsdf.inputs['Sheen Weight'].default_value = 0.4; bsdf.inputs['Sheen Roughness'].default_value = 0.5
except Exception: pass
m2.materials.append(mat)
fv = fin.vertex_groups.new(name='rib')
sm = fin.modifiers.new('smooth', 'SMOOTH'); sm.factor = 0.5; sm.iterations = int(os.environ.get('SMOOTH', '3'))
so = fin.modifiers.new('thick', 'SOLIDIFY'); so.thickness = MAT['thick']; so.offset = 1.0
sub = fin.modifiers.new('sub', 'SUBSURF'); sub.levels = 1; sub.render_levels = 1
bpy.ops.wm.save_as_mainfile(filepath=f'{OUT}/{GID}_hung.blend')
print('done', round(time.time() - t0), 's')
