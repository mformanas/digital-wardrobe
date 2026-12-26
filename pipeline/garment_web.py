"""Skin weights (.skin.bin) and body-follow data (.fit.bin) for a garment GLB with one or more meshes.
Data for every mesh is written one after the other, in the order the web page's loader visits them."""
import json, struct, sys, numpy as np, trimesh as tm, scipy.sparse as sp
from scipy.spatial import cKDTree
W = '/home/user/work'; REPO = '/home/claude/digital-wardrobe'; g = sys.argv[1]; path = f'{REPO}/assets/models/{g}.glb'
raw = open(path, 'rb').read(); jl = struct.unpack('<I', raw[12:16])[0]; J = json.loads(raw[20:20 + jl])
order = []
def walk(i):
    n = J['nodes'][i]
    if 'mesh' in n: order.append(n.get('name'))
    for c in n.get('children', []): walk(c)
for i in J['scenes'][J.get('scene', 0)]['nodes']: walk(i)
s = tm.load(path, process=False)
I4 = np.load(f'{W}/body/skin_v1_idx.npy').astype(int); W4 = np.load(f'{W}/body/skin_v1_w.npy'); NB = I4.max() + 1
V1 = tm.load(f'{REPO}/assets/models/body.glb', force='mesh', process=False).vertices; tree = cKDTree(V1)
av = np.load(f'{W}/body/v2_vertmap.npy')[:, 0]; first = np.full(len(V1), -1)
for j in range(len(av) - 1, -1, -1): first[av[j]] = j
def surf_ops(Vg, F):
    _, key = np.unique(np.round(Vg, 5), axis=0, return_inverse=True); key = key.ravel(); nk = key.max() + 1
    e = key[np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]]
    A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(nk, nk)).tocsr(); A.data[:] = 1
    M = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    Pm = sp.coo_matrix((np.ones(len(key)), (key, np.arange(len(key)))), shape=(nk, len(key))).tocsr()
    return key, M, Pm
def top4(acc):
    o = np.argsort(-acc, 1)[:, :4]; w = np.take_along_axis(acc, o, 1); w /= np.maximum(w.sum(1, keepdims=True), 1e-12); return o, w
def q255(w):
    w = np.round(w * 255).astype(np.int32); w[np.arange(len(w)), w.argmax(1)] += 255 - w.sum(1); return w.astype(np.uint8)
import os
WTS = np.load(os.environ['WEIGHTS']) if os.environ.get('WEIGHTS') else None
WT_TREE = cKDTree(WTS['V']) if WTS is not None else None
SI, SW, FA, FB, FW = [], [], [], [], []
for name in order:
    node = [n for n in s.graph.nodes_geometry if n == name][0]
    T, gname = s.graph[node]; assert np.allclose(T, np.eye(4)), name
    mesh = s.geometry[gname]; Vg, F = mesh.vertices, mesh.faces; n = len(Vg)
    key, M, Pm = surf_ops(Vg, F); cnt = np.asarray(Pm.sum(1)).ravel()[:, None]
    # skin: blend the nearest body points' bone weights, smoothed over the garment
    dist, nn = tree.query(Vg, k=4); wd = 1 / np.maximum(dist, 1e-4) ** 2; wd /= wd.sum(1, keepdims=True)
    acc = np.zeros((n, NB))
    for k in range(4):
        for j in range(4): np.add.at(acc, (np.arange(n), I4[nn[:, k], j]), wd[:, k] * W4[nn[:, k], j])
    Wk = (Pm @ acc) / cnt
    for _ in range(25): Wk = 0.5 * Wk + 0.5 * (M @ Wk)
    o, w = top4(Wk[key])
    if WTS is not None:     # use the weights the drape was un-posed with, from the nearest drape point
        _, j = WT_TREE.query(Vg); o, w = WTS['idx'][j], WTS['w'][j]
    SI.append(o); SW.append(w)
    # fit: 4 nearest body points, smoothed the same way
    d, nn8 = tree.query(Vg, k=8); w8 = 1 / np.maximum(d, 2e-3) ** 2; w8 /= w8.sum(1, keepdims=True)
    C = sp.csr_matrix((w8.ravel(), (np.repeat(np.arange(n), 8), nn8.ravel())), shape=(n, len(V1)))
    Ck = sp.diags(1 / cnt.ravel()) @ (Pm @ C)
    for _ in range(6): Ck = (0.5 * Ck + 0.5 * (M @ Ck)).tocsr()
    Ck = Ck[key].tocsr(); idx = np.zeros((n, 4), int); ww = np.zeros((n, 4))
    for i in range(n):
        row = Ck.getrow(i); oo = np.argsort(-row.data)[:4]; idx[i, :len(oo)] = row.indices[oo]; ww[i, :len(oo)] = row.data[oo]
    ww /= ww.sum(1, keepdims=True); FA.append(idx); FB.append(first[idx]); FW.append(ww)
    print(name, n, 'max body dist cm', round(dist[:, 0].max() * 100, 1))
SI, SW = np.concatenate(SI), np.concatenate(SW)
open(f'{REPO}/assets/models/{g}.skin.bin', 'wb').write(SI.astype(np.uint8).tobytes() + q255(SW).tobytes())
FA, FB, FW = np.concatenate(FA), np.concatenate(FB), np.concatenate(FW)
open(f'{REPO}/assets/models/{g}.fit.bin', 'wb').write(FA.astype(np.uint16).tobytes() + FB.astype(np.uint16).tobytes() + q255(FW).tobytes())
print('meshes', order, 'total verts', len(SI))
