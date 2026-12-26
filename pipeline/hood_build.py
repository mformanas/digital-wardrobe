"""Add a hood lying down on the back to a top's web .blend: outer fabric sheet + dark lining sheet, rising from the
neckline and falling over the upper back, kept just outside the garment. Removes the ribbed collar (a hood replaces it)."""
import bpy, bmesh, sys, os, numpy as np, math
from mathutils.kdtree import KDTree
a = sys.argv[sys.argv.index('--') + 1:]; BL, GID, OUT = a[0], a[1], a[2]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
for o in list(sc.objects):
    if o.name.endswith('_collar'): bpy.data.objects.remove(o)
tee = sc.objects[GID]; me = tee.data
V = np.array([v.co[:] for v in me.vertices]); F = np.array([p.vertices[:] for p in me.polygons])
# boundary loops
from collections import defaultdict
d = set()
for f in F:
    for i in range(3): d.add((f[i], f[(i + 1) % 3]))
nx = {}
for x, y in d:
    if (y, x) not in d: nx[x] = y
seen = set(); loops = []
for s in nx:
    if s in seen: continue
    L = []; c = s
    while c not in seen and c in nx: seen.add(c); L.append(c); c = nx[c]
    loops.append(L)
neck = max([L for L in loops if len(L) > 8], key=lambda L: V[L, 2].mean())
P = V[neck]; C = P.mean(0)
ang = np.arctan2(P[:, 0] - C[0], -(P[:, 1] - C[1]))      # 0 at the front (-y), pi at the back
o = np.argsort(ang); P = P[o]; ang = ang[o]; m = len(P)
# smooth the ring
for _ in range(4): P = 0.5 * P + 0.25 * (np.roll(P, 1, 0) + np.roll(P, -1, 0))
# normals of the garment for keeping the hood outside it
me.calc_normals_split() if hasattr(me, 'calc_normals_split') else None
N = np.array([v.normal[:] for v in me.vertices])
kd = KDTree(len(V))
for i, v in enumerate(V): kd.insert(v, i)
kd.balance()
def push_out(q, off):
    co, i, dist = kd.find(q); n = N[i].copy(); r = V[i] - np.array([C[0], C[1], V[i][2]])
    if n @ r < 0: n = -n   # normals point away from the body's axis
    dv = q - V[i]; h = dv @ n
    return q + n * (off - h) if h < off else q
K = 14
def sheet(off_extra, sign):
    pts = np.zeros((K + 1, m + 1, 3)); uv = np.zeros((K + 1, m + 1, 2))
    for j in range(m + 1):
        jj = j % m; p = P[jj]; out = np.array([p[0] - C[0], p[1] - C[1], 0.0]); out /= np.linalg.norm(out) + 1e-9
        b = (1 - math.cos(ang[jj])) / 2                       # 0 front, 1 back
        L = 0.012 + 0.24 * b ** 2.2                            # how far down the back it hangs
        rise = 0.012 + 0.03 * b
        for k in range(K + 1):
            t = k / K
            if t < 0.3:
                s = t / 0.3; q = p + np.array([0, 0, rise * math.sin(s * math.pi / 2)]) + out * (0.008 + (0.012 + 0.022 * b) * s)
            else:
                s = (t - 0.3) / 0.7
                q = p + np.array([0, 0, rise * math.cos(s * math.pi / 2) - L * s]) + out * (0.02 + 0.022 * b + 0.015 * b * math.sin(s * math.pi))
            if t > 0.15: q = push_out(q, 0.012 + off_extra + 0.01 * math.sin(min(1, t) * math.pi))
            pts[k, j] = q; uv[k, j] = (j / m * 3.0, t * 1.0)
    return pts, uv
def make(name, pts, uv, mat, flip):
    bm = bmesh.new(); vs = [[bm.verts.new(pts[k, j]) for j in range(m + 1)] for k in range(K + 1)]
    lay = bm.loops.layers.uv.new('UVMap')
    for k in range(K):
        for j in range(m):
            q = [vs[k][j], vs[k][j + 1], vs[k + 1][j + 1], vs[k + 1][j]]; qi = [(k, j), (k, j + 1), (k + 1, j + 1), (k + 1, j)]
            if flip: q = q[::-1]; qi = qi[::-1]
            f = bm.faces.new(q)
            for l, (a_, b_) in zip(f.loops, qi): l[lay].uv = uv[a_, b_]
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    mm = bpy.data.meshes.new(name); bm.to_mesh(mm); bm.free()
    for p in mm.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, mm); sc.collection.objects.link(ob); mm.materials.append(mat); return ob
outer_mat = tee.data.materials[0].copy(); outer_mat.name = GID + '_hood'
# outer sheet samples a plain patch of the back panel's fabric: remap uvs into it
po, uo = sheet(0.0, 1)
uo = np.c_[0.70 + uo[..., 0].ravel() * 0.03, 0.55 + uo[..., 1].ravel() * 0.10].reshape(uo.shape)
lin = bpy.data.materials.new(GID + '_lining'); lin.use_nodes = True
bs = lin.node_tree.nodes['Principled BSDF']; bs.inputs['Base Color'].default_value = (0.018, 0.022, 0.035, 1); bs.inputs['Roughness'].default_value = 0.85
du = np.roll(po, -1, 1) - np.roll(po, 1, 1); dv = np.gradient(po, axis=0); nn = np.cross(du, dv); nn /= np.linalg.norm(nn, axis=2, keepdims=True) + 1e-12
rad = po - np.array([C[0], C[1], 0]); rad[..., 2] = 0
nn = np.where((np.sum(nn * rad, axis=2) < 0)[..., None], -nn, nn)
pi_ = po - nn * 0.004; ui = uo
make(GID + '_hood', po, uo, outer_mat, False)
make(GID + '_hoodlining', pi_, ui, lin, True)
bpy.ops.wm.save_as_mainfile(filepath=OUT); print('hood ring', m)
