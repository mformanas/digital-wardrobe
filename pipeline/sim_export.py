"""Live-cloth data for the page: the drape's simulation mesh in the A-pose bind (y-up), its bone weights, body-follow data,
edges and bending pairs, how far each point may swing, nearby body points to collide with, and how each rendered vertex
sits on the simulation mesh. Writes assets/models/<gid>.sim.json + .sim.bin"""
import json, struct, sys, os, numpy as np, trimesh as tm, scipy.sparse as sp
from scipy.spatial import cKDTree
from collections import defaultdict
W = '/home/user/work'; REPO = '/home/claude/digital-wardrobe'
g, bindnpz = sys.argv[1], sys.argv[2]
D = np.load(bindnpz); Wt = np.load(bindnpz.replace('.npz', '_w.npz'))
Xf = Wt['V'].astype(np.float64); Ff = D['F'].astype(np.int64)
Vr_f = np.load(os.environ.get('RESTNPZ', bindnpz.replace('_bind', '_relaxed')))['V'].astype(np.float64)
# a coarser simulation mesh made from the same sewing pattern; its points take their places from the fine drape
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
src = open(f'{W}/scripts/hang_newton.py').read().split("wp.init()")[0].replace("import warp as wp, newton", "").replace("from newton import Mesh", "").replace("from newton.solvers import style3d", "")
os.environ.setdefault('FRONT_D', '9.5'); os.environ.setdefault('BACK_D', '1.8')
def pattern(area):
    os.environ['AREA'] = str(area); ns = {'__name__': 'x'}; sys.argv = ['x', g]; exec(src, ns)
    pc = np.zeros((ns['nxt'], 3)); pc[:ns['N'], :2] = ns['X']; bk = ns['bmap'][~ns['issew']]; pc[bk, :2] = ns['Xb'][~ns['issew']]; pc[bk, 2] = 1
    return pc, ns['F']
pf_, Ffine = pattern(1.0); assert len(pf_) == len(Xf) and (Ffine == Ff).all()
pc_, F = pattern(float(os.environ.get('SIM_AREA', '5')))
X = np.zeros((len(pc_), 3)); Vr = np.zeros_like(X); idx_near = np.zeros(len(pc_), int)
for side in (0, 1):
    fm = (pf_[:, 2] == side) | ((pf_[:, 2] == 0) & (side == 1) & np.isin(np.arange(len(pf_)), Ff[(pf_[Ff][:, :, 2] == 1).any(1)].ravel()))
    cm = pc_[:, 2] == side if side == 1 else pc_[:, 2] == 0
    for dst, srcV in ((X, Xf), (Vr, Vr_f)):
        li = LinearNDInterpolator(pf_[fm, :2], srcV[fm]); out = li(pc_[cm, :2]); bad = np.isnan(out[:, 0])
        out[bad] = NearestNDInterpolator(pf_[fm, :2], srcV[fm])(pc_[cm, :2][bad]); dst[cm] = out
_, idx_near = cKDTree(Xf).query(X)
# which simulation points are sleeve (they wrap the arm) and which are body panel
P = json.load(open(f'{W}/garments/{g}_pattern.json')); hwT = P['cfg']['width_cm'] / 2; slv = np.zeros(len(pc_))
for side_ in ('-1', '1'):
    sv = P['info'][side_]; s_ = int(side_); piv = np.array(sv['pivot']); ax = np.array(sv['axis'])
    proj = (pc_[:, :2] - piv) @ ax
    slv = np.maximum(slv, np.clip((proj + 1) / 6, 0, 1) * np.clip((s_ * pc_[:, 0] - (hwT - 4)) / 5, 0, 1))
sidx, sw = Wt['idx'][idx_near], Wt['w'][idx_near]; n = len(X)
print('coarse sim points', n, 'from', len(Xf))
# body v1 -> v2 index map, fit data (same as garment_web, without surface smoothing of the drape's own points)
V1 = tm.load(f'{REPO}/assets/models/body.glb', force='mesh', process=False).vertices; tree = cKDTree(V1)
av = np.load(f'{W}/body/v2_vertmap.npy')[:, 0]; first = np.full(len(V1), -1)
for j in range(len(av) - 1, -1, -1): first[av[j]] = j
d8, nn8 = tree.query(X, k=8); w8 = 1 / np.maximum(d8, 2e-3) ** 2; w8 /= w8.sum(1, keepdims=True)
e = np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]
A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr(); A.data[:] = 1
M = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
C = sp.csr_matrix((w8.ravel(), (np.repeat(np.arange(n), 8), nn8.ravel())), shape=(n, len(V1)))
for _ in range(6): C = (0.5 * C + 0.5 * (M @ C)).tocsr()
fa = np.zeros((n, 4), int); fw = np.zeros((n, 4))
for i in range(n):
    row = C.getrow(i); o = np.argsort(-row.data)[:4]; fa[i, :len(o)] = row.indices[o]; fw[i, :len(o)] = row.data[o]
fw /= fw.sum(1, keepdims=True)
# edges and bending pairs
ed = defaultdict(list)
for fi, f in enumerate(F):
    for k in range(3):
        a, b = sorted((f[k], f[(k + 1) % 3])); ed[(a, b)].append(f[(k + 2) % 3])
edges = np.array(list(ed.keys()))
bend = np.array([sorted(v) for v in ed.values() if len(v) == 2])
bnd = np.array(sorted({v for (a, b), o in ed.items() if len(o) == 1 for v in (a, b)}))
# swing allowance: little at the shoulders and collar, more towards the hem and sleeve ends
neck_y = X[bnd][X[bnd][:, 1] > X[bnd][:, 1].max() - 0.05][:, 1].mean()
drop = np.clip((neck_y - X[:, 1]) / 0.6, 0, 1)
maxd = (0.006 + 0.045 * drop ** 1.3).astype(np.float32)
# body collision candidates (v2 indices), found at the bind pose
_, cand = tree.query(X, k=8); cand2 = first[cand]
# rendered vertices -> closest spot on the simulation mesh
raw = open(f'{REPO}/assets/models/{g}.glb', 'rb').read(); jl = struct.unpack('<I', raw[12:16])[0]; J = json.loads(raw[20:20 + jl])
order = []
def walk(i):
    nd = J['nodes'][i]
    if 'mesh' in nd: order.append(nd.get('name'))
    for c in nd.get('children', []): walk(c)
for i in J['scenes'][J.get('scene', 0)]['nodes']: walk(i)
s = tm.load(f'{REPO}/assets/models/{g}.glb', process=False)
R = np.concatenate([s.geometry[s.graph[nm][1]].vertices for nm in order]); counts = [len(s.geometry[s.graph[nm][1]].vertices) for nm in order]
vf = defaultdict(list)
for fi, f in enumerate(F):
    for v in f: vf[v].append(fi)
_, near = cKDTree(X).query(R, k=4)
etri = np.zeros(len(R), int); ebar = np.zeros((len(R), 2)); eoff = np.zeros(len(R))
for r in range(len(R)):
    p = R[r]; best = None
    for fi in {f for v in near[r] for f in vf[v]}:
        a, b, c = X[F[fi]]; e0, e1 = b - a, c - a; nrm = np.cross(e0, e1); ln = np.linalg.norm(nrm)
        if ln < 1e-12: continue
        nrm /= ln; q = p - a; h = q @ nrm; q2 = q - h * nrm
        d00, d01, d11 = e0 @ e0, e0 @ e1, e1 @ e1; d20, d21 = q2 @ e0, q2 @ e1; den = d00 * d11 - d01 * d01
        v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den
        u = 1 - v - w; out = max(0, -u) + max(0, -v) + max(0, -w)
        score = abs(h) + out * 0.05
        if best is None or score < best[0]: best = (score, fi, v, w, h)
    _, etri[r], ebar[r, 0], ebar[r, 1], eoff[r] = best
q255 = lambda w: (lambda x: (x.__setitem__((np.arange(len(x)), x.argmax(1)), x[np.arange(len(x)), x.argmax(1)] + 255 - x.sum(1)) or x))(np.round(w * 255).astype(np.int32)).astype(np.uint8)
restE = np.linalg.norm(Vr[edges[:, 0]] - Vr[edges[:, 1]], axis=1).astype(np.float32)
restB = np.linalg.norm(Vr[bend[:, 0]] - Vr[bend[:, 1]], axis=1).astype(np.float32)
arrays = [('pos', X.astype(np.float32)), ('restE', restE), ('restB', restB), ('faces', F.astype(np.uint16)), ('skinIndex', sidx.astype(np.uint8)), ('skinWeight', q255(sw)),
          ('fitA', fa.astype(np.uint16)), ('fitB', first[fa].astype(np.uint16)), ('fitW', q255(fw)), ('edges', edges.astype(np.uint16)),
          ('bend', bend.astype(np.uint16)), ('maxd', maxd), ('cand', cand2.astype(np.uint16)), ('sleeve', np.round(slv * 255).astype(np.uint8)),
          ('embTri', etri.astype(np.uint16)), ('embBar', ebar.astype(np.float32)), ('embOff', eoff.astype(np.float32))]
blob = b''; meta = {'n': n, 'counts': counts, 'meshes': order, 'arrays': {}}
for k, a in arrays:
    while len(blob) % 4: blob += b'\0'
    a = np.ascontiguousarray(a); meta['arrays'][k] = [str(a.dtype), a.size, len(blob)]; blob += a.tobytes()
open(f'{REPO}/assets/models/{g}.sim.bin', 'wb').write(blob); json.dump(meta, open(f'{REPO}/assets/models/{g}.sim.json', 'w'))
print('sim', n, 'edges', len(edges), 'bend', len(bend), 'render', len(R), 'bytes', len(blob), 'max |off| mm', round(np.abs(eoff).max() * 1000, 1))
