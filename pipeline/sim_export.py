"""Live-cloth data for the page: the drape's simulation mesh in the A-pose bind (y-up), its bone weights, body-follow data,
edges and bending pairs, how far each point may swing, nearby body points to collide with, and how each rendered vertex
sits on the simulation mesh. Writes assets/models/<gid>.sim.json + .sim.bin"""
import json, struct, sys, os, numpy as np, trimesh as tm, scipy.sparse as sp
from scipy.spatial import cKDTree
from collections import defaultdict
W = '/home/user/work'; REPO = '/home/claude/digital-wardrobe'
g, bindnpz = sys.argv[1], sys.argv[2]
D = np.load(bindnpz); Wt = np.load(bindnpz.replace('.npz', '_w.npz'))
X = Wt['V'].astype(np.float64); F = D['F'].astype(np.int64); n = len(X)
sidx, sw = Wt['idx'], Wt['w']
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
Vr = np.load(os.environ.get('RESTNPZ', bindnpz.replace('_bind', '_relaxed')))['V']
restE = np.linalg.norm(Vr[edges[:, 0]] - Vr[edges[:, 1]], axis=1).astype(np.float32)
restB = np.linalg.norm(Vr[bend[:, 0]] - Vr[bend[:, 1]], axis=1).astype(np.float32)
arrays = [('pos', X.astype(np.float32)), ('restE', restE), ('restB', restB), ('faces', F.astype(np.uint16)), ('skinIndex', sidx.astype(np.uint8)), ('skinWeight', q255(sw)),
          ('fitA', fa.astype(np.uint16)), ('fitB', first[fa].astype(np.uint16)), ('fitW', q255(fw)), ('edges', edges.astype(np.uint16)),
          ('bend', bend.astype(np.uint16)), ('maxd', maxd), ('cand', cand2.astype(np.uint16)),
          ('embTri', etri.astype(np.uint16)), ('embBar', ebar.astype(np.float32)), ('embOff', eoff.astype(np.float32))]
blob = b''; meta = {'n': n, 'counts': counts, 'meshes': order, 'arrays': {}}
for k, a in arrays:
    while len(blob) % 4: blob += b'\0'
    a = np.ascontiguousarray(a); meta['arrays'][k] = [str(a.dtype), a.size, len(blob)]; blob += a.tobytes()
open(f'{REPO}/assets/models/{g}.sim.bin', 'wb').write(blob); json.dump(meta, open(f'{REPO}/assets/models/{g}.sim.json', 'w'))
print('sim', n, 'edges', len(edges), 'bend', len(bend), 'render', len(R), 'bytes', len(blob), 'max |off| mm', round(np.abs(eoff).max() * 1000, 1))
