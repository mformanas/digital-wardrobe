# For each garment vertex: 4 nearest body points (as v1 indices and the matching body-v2 vertex indices) and weights,
# smoothed over the garment surface. The page uses this to move each garment with the adjustable body.
import numpy as np, trimesh as tm, scipy.sparse as sp
from scipy.spatial import cKDTree
REPO = '/home/claude/digital-wardrobe'
V1 = tm.load(f'{REPO}/assets/models/body.glb', force='mesh', process=False).vertices
av = np.load('body/v2_vertmap.npy')[:, 0]  # split vertex -> anny index
first = np.full(V1.shape[0], -1); 
for j in range(len(av) - 1, -1, -1): first[av[j]] = j
assert (first >= 0).all()
tree = cKDTree(V1)
for g in ('tee-purple', 'tee-black', 'jeans', 'hoodie', 'jacket'):
    s = tm.load(f'{REPO}/assets/models/{g}.glb', process=False); mesh = list(s.geometry.values())[0]
    Vg, F = mesh.vertices, mesh.faces; n = len(Vg)
    d, nn = tree.query(Vg, k=8); w = 1 / np.maximum(d, 2e-3) ** 2; w /= w.sum(1, keepdims=True)
    C = sp.csr_matrix((w.ravel(), (np.repeat(np.arange(n), 8), nn.ravel())), shape=(n, len(V1)))
    _, key = np.unique(np.round(Vg, 5), axis=0, return_inverse=True); key = key.ravel(); nk = key.max() + 1
    e = key[np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]]
    A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(nk, nk)).tocsr(); A.data[:] = 1
    M = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    Pm = sp.coo_matrix((np.ones(n), (key, np.arange(n))), shape=(nk, n)).tocsr()
    Ck = sp.diags(1 / np.asarray(Pm.sum(1)).ravel()) @ (Pm @ C)
    for _ in range(6): Ck = (0.5 * Ck + 0.5 * (M @ Ck)).tocsr()
    Ck = Ck[key].tocsr()
    idx = np.zeros((n, 4), int); ww = np.zeros((n, 4))
    for i in range(n):
        row = Ck.getrow(i); o = np.argsort(-row.data)[:4]; idx[i, :len(o)] = row.indices[o]; ww[i, :len(o)] = row.data[o]
    ww /= ww.sum(1, keepdims=True)
    wq = np.round(ww * 255).astype(int); wq[np.arange(n), wq.argmax(1)] += 255 - wq.sum(1)
    open(f'{REPO}/assets/models/{g}.fit.bin', 'wb').write(idx.astype(np.uint16).tobytes() + first[idx].astype(np.uint16).tobytes() + wq.astype(np.uint8).tobytes())
    print(g, n)
