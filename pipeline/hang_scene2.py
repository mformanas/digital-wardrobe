"""Hanger + simulated tee (.npz) + a real ribbed collar band around the neck opening.
Smooth jersey textures from tee_fabric_tex.py; crisp sleeve and hem edges. Saves .blend."""
import bpy, sys, numpy as np, math, os
from collections import defaultdict
a = sys.argv[sys.argv.index('--') + 1:]; GID, NPZ, TAG = a[0], a[1], a[2]
W = '/home/user/work'
if os.environ.get('NOHANGER') == '1': bpy.ops.wm.read_factory_settings(use_empty=True)
else: bpy.ops.wm.open_mainfile(filepath=f'{W}/hang/{GID}_hung.blend')
sc = bpy.context.scene
for o in list(sc.objects):
    if o.type == 'MESH' and o.name not in ('bar_m', 'hook_m'): bpy.data.objects.remove(o)
D = np.load(NPZ); V, F, UV = D['V'].astype(np.float64), D['F'], D['UV']
# ---------- boundary loops (from directed boundary edges, so each rim vertex has one successor)
dset = set()
for f in F:
    for i in range(3): dset.add((int(f[i]), int(f[(i + 1) % 3])))
nxt = defaultdict(list)
for x_, y_ in dset:
    if (y_, x_) not in dset: nxt[x_].append(y_)
bed = [(x_, y_) for x_ in nxt for y_ in nxt[x_]]
seen = set(); loops = []
for s0 in list(nxt):
    if s0 in seen: continue
    loop = [s0]; seen.add(s0); cur = s0
    while True:
        cand = [y_ for y_ in nxt[cur] if y_ not in seen]
        if not cand: break
        cur = cand[0]; loop.append(cur); seen.add(cur)
    if len(loop) > 2: loops.append(loop)
loops.sort(key=lambda L: -np.mean(V[L, 2]))
neck = loops[0]

print('loops', [(len(L), round(float(np.mean(V[L, 2])), 3)) for L in loops])
bset = set(v for L in loops for v in L)
nbr = defaultdict(set)
for f in F:
    for i in range(3): nbr[f[i]].update((f[(i + 1) % 3], f[(i + 2) % 3]))
# vertex normals for offsetting
fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
vn = np.zeros_like(V)
for k in range(3): np.add.at(vn, F[:, k], fn)
vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
# ---------- tee mesh
def make_mesh(name, verts, faces, uvs_corner):
    me = bpy.data.meshes.new(name); me.from_pydata(verts.tolist(), [], faces.tolist()); me.update()
    uv = me.uv_layers.new(name='UVMap'); uvd = uvs_corner.reshape(-1, 2)
    for poly in me.polygons:
        for k, li in enumerate(poly.loop_indices): uv.data[li].uv = uvd[poly.index * len(poly.vertices) + k]
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob); return ob
tee = make_mesh(GID, V, F, UV)
def material(name, alb, nrm, rough, nstr):
    mt = bpy.data.materials.new(name); mt.use_nodes = True; nt = mt.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(b.outputs[0], out.inputs[0])
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(alb); nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(nrm); n.image.colorspace_settings.name = 'Non-Color'
    nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = nstr
    nt.links.new(n.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = rough
    try: b.inputs['Sheen Weight'].default_value = 0.25; b.inputs['Sheen Roughness'].default_value = 0.4
    except Exception: pass
    return mt
tee.data.materials.append(material(GID, f'{W}/garments/{GID}_albedo2.jpg', f'{W}/garments/{GID}_normal2.jpg', 0.72, 0.6))
# keep openings crisp: no smoothing on the two outer rings of every opening
ring1 = set(n for v in bset for n in nbr[v]) | bset
vg = tee.vertex_groups.new(name='inner')
vg.add([i for i in range(len(V)) if i not in ring1], 1.0, 'REPLACE')
sm = tee.modifiers.new('smooth', 'SMOOTH'); sm.factor = 0.5; sm.iterations = int(os.environ.get('SMOOTH', '5')); sm.vertex_group = 'inner'
if os.environ.get('TEE_SOLID', '1') == '1':
    so = tee.modifiers.new('thick', 'SOLIDIFY'); so.thickness = 0.0018; so.offset = 1.0; so.use_even_offset = False
sub = tee.modifiers.new('sub', 'SUBSURF'); sub.levels = 1; sub.render_levels = 1
# ---------- collar band: continues the fabric past the neck edge by BAND cm, curling up a little
BAND = float(os.environ.get('COLLAR_CM', '2.2')) / 100; K = 5
L = neck; P = V[L].copy(); n = len(L)
for _ in range(int(os.environ.get('RIMSM', '4'))): P = 0.5 * P + 0.25 * (np.roll(P, 1, 0) + np.roll(P, -1, 0))
dirs = []
for i, v in enumerate(L):
    inner = [q for q in nbr[v] if q not in bset]
    q = V[inner].mean(0) if inner else V[v] - vn[v] * 0.01
    d = V[v] - q; d -= vn[v] * (d @ vn[v]); d /= max(np.linalg.norm(d), 1e-9)
    dirs.append(d)
dirs = np.array(dirs)
for _ in range(int(os.environ.get('DIRSM', '30'))): dirs = 0.5 * dirs + 0.25 * (np.roll(dirs, 1, 0) + np.roll(dirs, -1, 0))
up = np.array([0, 0, 1.0]); curl = float(os.environ.get('CURL', '0.35'))
dirs = dirs + curl * up; dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
cv = []; cf = []; cuv = []
seglen = np.linalg.norm(np.roll(P, -1, 0) - P, axis=1); s = np.r_[0, np.cumsum(seglen)[:-1]]
OVL = float(os.environ.get('OVERLAP', '0.004'))
for k in range(K + 1):
    cv.append(P + dirs * (BAND + OVL) * k / K - dirs * OVL + vn[L] * 0.0012 * (1 - k / K))
cv = np.concatenate(cv)
for k in range(K):
    for i in range(n):
        j = (i + 1) % n
        a0, a1, b0, b1 = k * n + i, k * n + j, (k + 1) * n + i, (k + 1) * n + j
        cf.append([a0, a1, b1, b0])
        u0 = s[i] / 0.04; u1 = (s[i] + seglen[i]) / 0.04
        cuv.append([[u0, k / K], [u1, k / K], [u1, (k + 1) / K], [u0, (k + 1) / K]])
collar = make_mesh(GID + '_collar', cv, np.array(cf), np.array(cuv))
collar.data.materials.append(material(GID + '_rib', (f'{W}/garments/{GID}_rib_albedo.jpg' if os.path.exists(f'{W}/garments/{GID}_rib_albedo.jpg') else f'{W}/garments/rib_albedo.jpg'), (f'{W}/garments/{GID}_rib_normal.jpg' if os.path.exists(f'{W}/garments/{GID}_rib_normal.jpg') else f'{W}/garments/rib_normal.jpg'), 0.8, 0.8))
so2 = collar.modifiers.new('thick', 'SOLIDIFY'); so2.thickness = 0.0035; so2.offset = 0.0; so2.use_even_offset = True
sub2 = collar.modifiers.new('sub', 'SUBSURF'); sub2.levels = 1; sub2.render_levels = 1
# ---------- turned-up hems inside the cuffs and the bottom hem (gives the edges their folded thickness)
hv = []; hf = []; huv = []; base_i = 0
uvv = np.zeros((len(V), 2)); 
for fi, f in enumerate(F):
    for k in range(3): uvv[f[k]] = UV[fi, k]
for Lh in (loops[1:] if os.environ.get('HEMS', '0') == '1' else []):
    Ph = V[Lh]; m = len(Lh); C = Ph.mean(0)
    dh = []
    for v in Lh:
        inner = [q for q in nbr[v] if q not in bset]
        q = V[inner].mean(0) if inner else V[v]
        d = q - V[v]; d -= vn[v] * (d @ vn[v]); d /= max(np.linalg.norm(d), 1e-9); dh.append(d)
    dh = np.array(dh)
    for _ in range(4): dh = 0.5 * dh + 0.25 * (np.roll(dh, 1, 0) + np.roll(dh, -1, 0))
    ins = np.sign(((C - Ph) * vn[Lh]).sum(1))[:, None] * vn[Lh]
    HB = 0.025; KH = 3
    for k in range(KH + 1): hv.append(Ph + dh * HB * k / KH + ins * 0.0024)
    for k in range(KH):
        for i in range(m):
            j = (i + 1) % m
            a0, a1, b0, b1 = base_i + k * m + i, base_i + k * m + j, base_i + (k + 1) * m + i, base_i + (k + 1) * m + j
            hf.append([a0, a1, b1, b0]); huv.append([uvv[Lh[i]], uvv[Lh[j]], uvv[Lh[j]], uvv[Lh[i]]])
    base_i += (KH + 1) * m
if hv:
    hem = make_mesh(GID + '_hems', np.concatenate(hv), np.array(hf), np.array(huv))
    hem.data.materials.append(tee.data.materials[0])
    so3 = hem.modifiers.new('thick', 'SOLIDIFY'); so3.thickness = 0.0015; so3.offset = 0.0
bar = bpy.data.objects.get('bar_m')
if bar: bar.scale[0] = float(os.environ.get('BARX', '0.93'))
bpy.ops.wm.save_as_mainfile(filepath=os.environ.get('OUTBLEND', f'{W}/hang/{GID}_{TAG}.blend'))
print('saved scene', len(V), 'verts; collar', len(cv))
